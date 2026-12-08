# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The release installer, packaging/install.py (plan item 11.2, acceptance 2), against a fake package, a fake Blender
and temporary folders standing in for the user's real content directory and Daz Studio. Nothing here starts Daz Studio
or Blender or touches the real setup: Env's registry, process list, program runs and elevation are all replaced.
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

import _support

INSTALL_PY = os.path.join(_support.ROOT, "packaging", "install.py")


def load_installer():
    spec = importlib.util.spec_from_file_location("ferry_install", INSTALL_PY)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


inst = load_installer()


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def make_package(root):
    pkg = os.path.join(root, "pkg")
    write(os.path.join(pkg, "Content", "Scripts", "DazBlenderBridge", "Send to Blender.dsa"), b"// send\n")
    write(os.path.join(pkg, "Content", "Scripts", "DazBlenderBridge", "dbb_export.js"), b"// export\n")
    write(os.path.join(pkg, "daz", inst.DLL), b"MZ plugin")
    write(os.path.join(pkg, "blender", f"{inst.EXT_ID}-0.1.0.zip"), b"PK zip")
    write(os.path.join(pkg, "VERSION"), b"0.1.0\n")
    return pkg


class FakeEnv(inst.Env):
    """Env whose outside world is a few folders: `real` stands for the user's real content directory and Daz Studio,
    reached only through the registry; Blender is simulated on the files of BLENDER_USER_RESOURCES/<version>."""

    def __init__(self, root, running=(), redirect=("content", "plugins", "blender")):
        self.real = os.path.join(root, "real")
        os.makedirs(os.path.join(self.real, "My Library"), exist_ok=True)
        os.makedirs(os.path.join(self.real, "DAZStudio6", "plugins"), exist_ok=True)
        write(os.path.join(self.real, "DAZStudio6", "DAZStudio.exe"))
        environ = {"SystemRoot": os.environ.get("SystemRoot", r"C:\Windows")}
        if "blender" in redirect:
            environ["BLENDER_USER_RESOURCES"] = os.path.join(root, "blender-profiles")
        super().__init__(data=os.path.join(root, "data"), environ=environ,
                         program_files=os.path.join(root, "program-files"),
                         content_dir=os.path.join(root, "content") if "content" in redirect else None,
                         daz_plugins=os.path.join(root, "plugins") if "plugins" in redirect else None)
        if self.daz_plugins:
            os.makedirs(self.daz_plugins, exist_ok=True)
        self.running = set(running)
        self.commands = []
        self.real_prefs_loaded = []  # Blender started with BLENDER_USER_RESOURCES missing reads the real preferences

    def registry(self):
        return {"ContentDir0": os.path.join(self.real, "My Library"),
                "InstallPath-64": os.path.join(self.real, "DAZStudio6")}

    def processes(self):
        return set(self.running)

    def elevate(self, parameters):
        raise AssertionError("a test must never ask for administrator rights")

    def run(self, cmd, timeout=300, environ=None):
        self.commands.append(list(cmd))
        profile = (environ or self.environ).get("BLENDER_USER_RESOURCES") or os.path.join(self.real, "blender-profile")
        if (environ or self.environ).get("BLENDER_USER_RESOURCES") and not os.path.isdir(profile):
            self.real_prefs_loaded.append(profile)
        ext = os.path.join(profile, "extensions")
        prefs = os.path.join(profile, "prefs.json")
        enabled = []
        if os.path.isfile(prefs):
            with open(prefs, encoding="utf-8") as f:
                enabled = json.load(f)
        out = ""
        if "install-file" in cmd:
            write(os.path.join(ext, "user_default", inst.EXT_ID, "blender_manifest.toml"))
            enabled = sorted(set(enabled) | {f"bl_ext.user_default.{inst.EXT_ID}"})
        elif "remove" in cmd:
            pkg = cmd[cmd.index("remove") + 1].split(".", 1)[1]
            shutil.rmtree(os.path.join(ext, "user_default", pkg), ignore_errors=True)
            enabled = [e for e in enabled if e != f"bl_ext.user_default.{pkg}"]
        elif "--python-expr" in cmd:
            d = os.path.join(ext, "user_default")
            out = "FERRY-STATE " + json.dumps({
                "enabled": f"bl_ext.user_default.{inst.EXT_ID}" in enabled,
                "installed": os.path.isfile(os.path.join(d, inst.EXT_ID, "blender_manifest.toml")),
                "folder": d, "user_data": os.path.join(ext, ".user", "user_default", inst.EXT_ID)}) + "\n"
        write(prefs, json.dumps(enabled).encode())
        return types.SimpleNamespace(returncode=0, stdout=out, stderr="")

    def blender_commands(self, verb):
        return [c for c in self.commands if verb in c]


def fake_blenders(env, versions=((4, 5), (5, 2), (5, 3))):
    for v in versions:
        folder = os.path.join(env.program_files, "Blender Foundation", f"Blender {v[0]}.{v[1]}")
        os.makedirs(os.path.join(folder, f"{v[0]}.{v[1]}"), exist_ok=True)
        write(os.path.join(folder, "blender.exe"))


def files_under(folder):
    return sorted(os.path.relpath(os.path.join(d, f), folder) for d, _, names in os.walk(folder) for f in names)


def run(env, action, package=None, *extra):
    args = inst.parse([action, "--yes", *extra])
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        if action == "install":
            code = inst.install(env, args, package)
        elif action == "uninstall":
            code = inst.uninstall(env, args)
        else:
            code = inst.status(env, args, package)
    return code, out.getvalue()


class InstallerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ferry-installer-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pkg = make_package(self.tmp)

    def env(self, **kw):
        env = FakeEnv(self.tmp, **kw)
        fake_blenders(env)
        return env

    def scripts(self, env):
        return os.path.join(env.content_dir, "Scripts", "DazBlenderBridge")

    def assert_real_untouched(self, env):
        self.assertEqual(files_under(os.path.join(env.real, "My Library")), [])
        self.assertEqual(files_under(os.path.join(env.real, "DAZStudio6", "plugins")), [])
        self.assertFalse(os.path.exists(os.path.join(env.real, "blender-profile", "extensions")))

    # -- test mode: a step whose location is not redirected is refused --------------------------------------------

    def test_scripts_refused_without_content_dir(self):
        env = self.env(redirect=("plugins", "blender"))
        code, out = run(env, "install", self.pkg)
        self.assertEqual(code, 1, out)
        self.assertIn("✗ DAZ 脚本", out)
        self.assert_real_untouched(env)

    def test_plugin_refused_without_daz_plugins(self):
        env = self.env(redirect=("content", "blender"))
        code, out = run(env, "install", self.pkg)
        self.assertEqual(code, 1, out)
        self.assertIn("✗ DAZ 插件", out)
        self.assert_real_untouched(env)

    def test_blender_refused_without_user_resources(self):
        env = self.env(redirect=("content", "plugins"))
        code, out = run(env, "install", self.pkg)
        self.assertEqual(code, 1, out)
        self.assertIn("✗ Blender 扩展", out)
        self.assertEqual(env.blender_commands("install-file"), [])
        self.assert_real_untouched(env)

    def test_uninstall_refused_in_test_mode_without_content_dir(self):
        env = self.env()
        self.assertEqual(run(env, "install", self.pkg)[0], 0)
        bare = FakeEnv(self.tmp, redirect=("plugins", "blender"))
        code, out = run(bare, "uninstall")
        self.assertEqual(code, 1, out)
        self.assertEqual(len(files_under(self.scripts(env))), 2)

    # -- a running program skips its steps ---------------------------------------------------------------------------

    def test_daz_running_skips_the_daz_steps(self):
        env = self.env(running={"dazstudio.exe"})
        code, out = run(env, "install", self.pkg)
        self.assertEqual(code, 0, out)
        self.assertIn("– DAZ 脚本：跳过", out)
        self.assertIn("– DAZ 插件：跳过", out)
        self.assertFalse(os.path.exists(self.scripts(env)))
        self.assertEqual(files_under(env.daz_plugins), [])
        self.assertIn("✓ Blender 扩展", out)

    def test_daz_running_skips_the_daz_uninstall(self):
        env = self.env()
        self.assertEqual(run(env, "install", self.pkg)[0], 0)
        env.running = {"dazstudio.exe"}
        code, out = run(env, "uninstall")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(files_under(self.scripts(env))), 2)
        self.assertEqual(files_under(env.daz_plugins), [inst.DLL])

    def test_blender_running_skips_the_blender_step(self):
        env = self.env(running={"blender.exe"})
        code, out = run(env, "install", self.pkg)
        self.assertEqual(code, 0, out)
        self.assertIn("– Blender 扩展：跳过", out)
        self.assertEqual(env.blender_commands("install-file"), [])
        self.assertEqual(len(files_under(self.scripts(env))), 2)
        env.running = set()
        self.assertEqual(run(env, "install", self.pkg)[0], 0)
        env.running = {"blender.exe"}
        run(env, "uninstall")
        self.assertEqual(env.blender_commands("remove"), [])

    # -- install and uninstall -------------------------------------------------------------------------------------

    def test_install_puts_each_part_in_place(self):
        env = self.env()
        code, out = run(env, "install", self.pkg)
        self.assertEqual(code, 0, out)
        self.assertEqual(files_under(self.scripts(env)), ["Send to Blender.dsa", "dbb_export.js"])
        self.assertEqual(files_under(env.daz_plugins), [inst.DLL])
        installed = [c for c in env.blender_commands("install-file")]
        self.assertEqual([os.path.basename(os.path.dirname(c[0])) for c in installed], ["Blender 5.2", "Blender 5.3"])
        for v in ("5.2", "5.3"):
            prof = os.path.join(env.environ["BLENDER_USER_RESOURCES"], v)
            self.assertTrue(os.path.isfile(os.path.join(prof, "extensions", "user_default", inst.EXT_ID,
                                                        "blender_manifest.toml")))
        record = inst.read_record(env)
        self.assertEqual(record["version"], "0.1.0")
        self.assertEqual(sorted(record["scripts"]["files"]), ["Send to Blender.dsa", "dbb_export.js"])
        self.assert_real_untouched(env)
        self.assertEqual(run(env, "status", self.pkg)[0], 0)
        # 2026-12-08: Blender 5.2 and 5.3 load the user's real preferences while BLENDER_USER_RESOURCES is missing
        self.assertEqual(env.real_prefs_loaded, [])

    def test_uninstall_leaves_other_files_and_extensions(self):
        env = self.env()
        self.assertEqual(run(env, "install", self.pkg)[0], 0)
        mine = os.path.join(self.scripts(env), "my own script.dsa")
        write(mine, b"// the user's")
        changed = os.path.join(self.scripts(env), "dbb_export.js")
        write(changed, b"// edited by the user")
        neighbour = os.path.join(env.content_dir, "Scripts", "Other", "tool.dsa")
        write(neighbour)
        other_ext = os.path.join(env.environ["BLENDER_USER_RESOURCES"], "5.3", "extensions", "user_default",
                                 "other_ext", "blender_manifest.toml")
        write(other_ext)
        code, out = run(env, "uninstall")
        self.assertEqual(code, 0, out)
        self.assertEqual(files_under(self.scripts(env)), ["dbb_export.js", "my own script.dsa"])
        self.assertTrue(os.path.isfile(neighbour))
        self.assertTrue(os.path.isfile(other_ext))
        self.assertEqual(files_under(env.daz_plugins), [])
        for v in ("5.2", "5.3"):
            self.assertFalse(os.path.exists(os.path.join(env.environ["BLENDER_USER_RESOURCES"], v, "extensions",
                                                         "user_default", inst.EXT_ID)))
        self.assertEqual([c[-1] for c in env.blender_commands("remove")], [f"user_default.{inst.EXT_ID}"] * 2)
        self.assertFalse(os.path.exists(env.data))

    def test_uninstall_removes_the_folder_it_emptied_and_the_extension_user_data(self):
        env = self.env()
        self.assertEqual(run(env, "install", self.pkg)[0], 0)
        user_data = os.path.join(env.environ["BLENDER_USER_RESOURCES"], "5.2", "extensions", ".user", "user_default",
                                 inst.EXT_ID, "settings.json")
        write(user_data)
        self.assertEqual(run(env, "uninstall")[0], 0)
        self.assertFalse(os.path.exists(self.scripts(env)))
        self.assertTrue(os.path.isdir(os.path.join(env.content_dir, "Scripts")))
        self.assertFalse(os.path.exists(os.path.dirname(user_data)))

    def test_uninstall_refuses_a_record_outside_the_content_dir(self):
        env = self.env()
        elsewhere = os.path.join(self.tmp, "elsewhere", "Scripts", "DazBlenderBridge")
        write(os.path.join(elsewhere, "Send to Blender.dsa"), b"// send\n")
        inst.write_record(env, {"scripts": {"folder": elsewhere,
                                            "files": {"Send to Blender.dsa": inst.sha256(
                                                os.path.join(elsewhere, "Send to Blender.dsa"))}}})
        code, out = run(env, "uninstall", None, "--skip", "plugin,blender")
        self.assertEqual(code, 1, out)
        self.assertTrue(os.path.isfile(os.path.join(elsewhere, "Send to Blender.dsa")))

    def test_reinstall_after_an_update(self):
        env = self.env()
        self.assertEqual(run(env, "install", self.pkg)[0], 0)
        write(os.path.join(self.pkg, "Content", "Scripts", "DazBlenderBridge", "dbb_export.js"), b"// export 2\n")
        self.assertEqual(run(env, "install", self.pkg)[0], 0)
        with open(os.path.join(self.scripts(env), "dbb_export.js"), "rb") as f:
            self.assertEqual(f.read(), b"// export 2\n")
        self.assertEqual(run(env, "uninstall")[0], 0)
        self.assertFalse(os.path.exists(self.scripts(env)))

    def test_find_blenders_from_5_2_on(self):
        env = self.env()
        self.assertEqual([v for v, _ in inst.find_blenders(env)], [(5, 2), (5, 3)])

    def test_skip_names_steps(self):
        env = self.env()
        code, out = run(env, "install", self.pkg, "--skip", "plugin,blender")
        self.assertEqual(code, 0, out)
        self.assertEqual(files_under(env.daz_plugins), [])
        self.assertEqual(env.blender_commands("install-file"), [])
        with self.assertRaises(SystemExit):
            run(env, "install", self.pkg, "--skip", "clients")


@unittest.skipUnless(sys.platform == "win32", "install.cmd is for Windows")
class InstallCmdTest(unittest.TestCase):
    def test_line_endings(self):
        for name in ("install.cmd", "uninstall.cmd"):
            with open(os.path.join(_support.ROOT, "packaging", name), "rb") as f:
                data = f.read()
            self.assertEqual(data.count(b"\n"), data.count(b"\r\n"), name)

    def test_status_through_install_cmd(self):
        tmp = tempfile.mkdtemp(prefix="ferry-cmd-")
        self.addCleanup(shutil.rmtree, tmp, True)
        pkg = make_package(tmp)
        for name in ("install.cmd", "uninstall.cmd", "install.py"):
            shutil.copyfile(os.path.join(_support.ROOT, "packaging", name), os.path.join(pkg, name))
        for d in ("data", "content", "plugins", "profiles", "program-files"):
            os.makedirs(os.path.join(tmp, d))
        environ = dict(os.environ, FERRY_NO_PAUSE="1", BLENDER_USER_RESOURCES=os.path.join(tmp, "profiles"))
        r = subprocess.run(["cmd", "/c", os.path.join(pkg, "install.cmd"), "status",
                            "--data", os.path.join(tmp, "data"), "--content-dir", os.path.join(tmp, "content"),
                            "--daz-plugins", os.path.join(tmp, "plugins"),
                            "--program-files", os.path.join(tmp, "program-files")],
                           capture_output=True, env=environ, stdin=subprocess.DEVNULL, timeout=120)
        out = r.stdout.decode("utf-8", "replace")
        self.assertEqual(r.returncode, 0, out + r.stderr.decode("utf-8", "replace"))
        self.assertIn("安装记录：没有", out)
        self.assertIn("DAZ 插件：没有安装", out)


if __name__ == "__main__":
    unittest.main()
