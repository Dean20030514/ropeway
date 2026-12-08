# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Ferry installer (plan item 11.2), at the root of the release package: install.cmd and uninstall.cmd run it with a
Python 3.13 or newer (Blender's own will do). Standard library only, one file.

    python -I install.py [install|uninstall|status] [--skip scripts,plugin,blender] [--yes]

Steps, each changing only what it owns:
- scripts: Content/Scripts/DazBlenderBridge of the package into Daz Studio's first content directory (ContentDir0 in
  HKCU\\Software\\DAZ\\Studio6). Uninstall removes only the files it installed, and only while they are unchanged;
  anything else in that folder stays.
- plugin: daz/dsp_DazBlenderBridge.dll into Daz Studio's plugins folder (Program Files: the user answers UAC).
- blender: the extension dbb_bridge into every Blender 5.2 or newer under Program Files, enabled. Uninstall removes that
  extension only.
A Daz step is skipped while Daz Studio runs, the Blender step while Blender runs. What was installed is recorded in
%LOCALAPPDATA%\\Ferry\\install.json.

Tests pass --data <folder>: every step must then be redirected too (--content-dir, --daz-plugins,
BLENDER_USER_RESOURCES), or it is refused, so a test never reaches the user's real setup.
Messages for users are Simplified Chinese.
"""

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

NAME = "Ferry"
EXT_ID = "dbb_bridge"
DLL = "dsp_DazBlenderBridge.dll"
SCRIPTS_REL = os.path.join("Scripts", "DazBlenderBridge")
MIN_BLENDER = (5, 2)
STEPS = ("scripts", "plugin", "blender")


class Refused(Exception):
    """A step that cannot be done safely or failed; the message says why (for the user)."""


class Skipped(Exception):
    """A step left for later because the user has to do something first (close Daz Studio or Blender)."""


# ---- where things are ------------------------------------------------------------------------------------------------

def registry_daz():
    """{value name: value} of HKCU\\Software\\DAZ\\Studio6 (the user's real Daz Studio settings), read only."""
    try:
        import winreg
    except ImportError:
        return {}
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\DAZ\Studio6") as key:
            i = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(key, i)
                except OSError:
                    break
                out[name] = value
                i += 1
    except OSError:
        pass
    return out


class Env:
    """Where things are and how programs run: tests redirect every part that reaches outside."""

    def __init__(self, data=None, environ=None, program_files=None, content_dir=None, daz_plugins=None):
        self.sandbox = data is not None
        self.environ = dict(os.environ if environ is None else environ)
        local = self.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        self.data = os.path.abspath(data) if data else os.path.join(local, NAME)
        self.program_files = program_files or self.environ.get("ProgramFiles", r"C:\Program Files")
        self.content_dir = os.path.abspath(content_dir) if content_dir else None
        self.daz_plugins = os.path.abspath(daz_plugins) if daz_plugins else None

    def registry(self):
        return registry_daz()

    def run(self, cmd, timeout=300, environ=None):
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=self.environ if environ is None else environ, timeout=timeout,
                              stdin=subprocess.DEVNULL)

    def processes(self):
        """Lower-case image names of the running processes."""
        r = self.run(["tasklist", "/FO", "CSV", "/NH"], timeout=60)
        return {line.split('","')[0].strip('"').lower() for line in r.stdout.splitlines() if line.startswith('"')}

    def blender_environ(self, version):
        """The environment for one Blender version. In tests BLENDER_USER_RESOURCES stands for the folder that holds
        one profile per version (as %APPDATA%\\Blender Foundation\\Blender does), so each version keeps its own."""
        environ = dict(self.environ)
        if self.sandbox and environ.get("BLENDER_USER_RESOURCES"):
            folder = os.path.join(environ["BLENDER_USER_RESOURCES"], "%d.%d" % version)
            os.makedirs(folder, exist_ok=True)  # while it is missing Blender loads the user's real preferences
            environ["BLENDER_USER_RESOURCES"] = folder
        return environ

    def elevate(self, parameters):
        """Run cmd.exe with `parameters` as administrator (the user answers the UAC prompt). Returns its exit code,
        or None when the user said no."""
        import ctypes
        from ctypes import wintypes

        class Info(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                        ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                        ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                        ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                        ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                        ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

        shell32, kernel32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("kernel32")
        shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(Info)]
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        cmd = os.path.join(self.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
        info = Info(cbSize=ctypes.sizeof(Info), fMask=0x40, lpVerb="runas", lpFile=cmd,  # SEE_MASK_NOCLOSEPROCESS
                    lpParameters=parameters, nShow=0)
        if not shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
            return None
        kernel32.WaitForSingleObject(info.hProcess, 0xFFFFFFFF)
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        kernel32.CloseHandle(info.hProcess)
        return code.value


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def tail(r, n=600):
    text = ((r.stdout or "") + (r.stderr or "")).strip()
    return text[-n:] if text else f"退出码 {r.returncode}"


def package_version(package):
    """The version in the package's VERSION file, or None."""
    try:
        with open(os.path.join(package, "VERSION"), encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


# ---- guards: each one keeps a step away from something it must not touch --------------------------------------------

def guard_content_redirected(env):
    if env.sandbox and not env.content_dir:
        raise Refused("测试模式（--data）下要同时给 --content-dir，否则会装进真实的 DAZ 内容目录")


def guard_plugins_redirected(env):
    if env.sandbox and not env.daz_plugins:
        raise Refused("测试模式（--data）下要同时给 --daz-plugins，否则会装进真实的 DAZ Studio")


def guard_blender_redirected(env):
    if env.sandbox and not env.environ.get("BLENDER_USER_RESOURCES"):
        raise Refused("测试模式（--data）下要同时设 BLENDER_USER_RESOURCES，否则会装进真实的 Blender 配置")


def guard_daz_closed(env):
    if "dazstudio.exe" in env.processes():
        raise Skipped("DAZ Studio 正开着：关掉所有 DAZ Studio 后再运行一次")


def guard_blender_closed(env):
    if "blender.exe" in env.processes():
        raise Skipped("Blender 正开着（它退出时会写回偏好设置）：关掉所有 Blender 后再运行一次")


# ---- the record ------------------------------------------------------------------------------------------------------

def record_path(env):
    return os.path.join(env.data, "install.json")


def read_record(env):
    try:
        with open(record_path(env), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_record(env, record):
    os.makedirs(env.data, exist_ok=True)
    tmp = record_path(env) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    os.replace(tmp, record_path(env))


# ---- Daz Studio: the scripts -----------------------------------------------------------------------------------------

def content_dir(env):
    """Daz Studio's first content directory: the one the scripts go into."""
    if env.content_dir:
        return env.content_dir
    guard_content_redirected(env)
    first = env.registry().get("ContentDir0")
    if first:
        return os.path.normpath(first)
    for path in (os.path.join(os.path.expanduser("~"), "Documents", "DAZ 3D", "Studio", "My Library"),
                 os.path.join(env.environ.get("PUBLIC", r"C:\Users\Public"), "Documents", "My DAZ 3D Library")):
        if os.path.isdir(path):
            return path
    raise Skipped("没有找到 DAZ Studio 的内容目录（先运行一次 DAZ Studio）；也可以把发布包的 Content 文件夹"
                  "手动复制进一个内容目录")


def package_scripts(package):
    """{file name: sha256} of the package's Content/Scripts/DazBlenderBridge."""
    folder = os.path.join(package, "Content", SCRIPTS_REL)
    if not os.path.isdir(folder):
        raise Refused(f"发布包里没有 Content\\{SCRIPTS_REL}")
    return {n: sha256(os.path.join(folder, n)) for n in sorted(os.listdir(folder))
            if os.path.isfile(os.path.join(folder, n))}


def install_scripts(env, package, record):
    files = package_scripts(package)
    root = content_dir(env)
    guard_daz_closed(env)
    dest = os.path.join(root, SCRIPTS_REL)
    os.makedirs(dest, exist_ok=True)
    for name in files:
        shutil.copyfile(os.path.join(package, "Content", SCRIPTS_REL, name), os.path.join(dest, name))
    wrong = [n for n, h in files.items() if sha256(os.path.join(dest, n)) != h]
    if wrong:
        raise Refused(f"这些脚本没有复制好：{', '.join(wrong)}")
    old = record.get("scripts") or {}
    if old.get("folder") and os.path.normcase(old["folder"]) != os.path.normcase(dest):
        record.setdefault("old_scripts", []).append(old)  # an earlier install elsewhere: uninstall cleans it too
    record["scripts"] = {"folder": dest, "files": files}
    return [f"{dest}（{len(files)} 个文件）"]


def remove_scripts(entry):
    """Remove the recorded files that are unchanged; returns (removed, kept)."""
    folder, removed, kept = entry["folder"], [], []
    for name, digest in sorted((entry.get("files") or {}).items()):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        if sha256(path) != digest:
            kept.append(f"{path}（装好后被改过，留着）")
            continue
        os.remove(path)
        removed.append(path)
    try:
        os.rmdir(folder)  # only when nothing else is in it
    except OSError:
        if os.path.isdir(folder) and os.listdir(folder):
            kept.append(f"{folder} 里还有别的文件，文件夹留着")
    return removed, kept


def uninstall_scripts(env, record):
    entries = [e for e in [record.get("scripts"), *(record.get("old_scripts") or [])] if e]
    if not entries:
        return ["没有安装记录，没有删任何脚本"]
    if not env.content_dir:
        guard_content_redirected(env)
    elif any(not os.path.normcase(e["folder"]).startswith(os.path.normcase(env.content_dir)) for e in entries):
        raise Refused(f"安装记录里的脚本文件夹不在 {env.content_dir} 下，没有删除")
    guard_daz_closed(env)
    notes = []
    for e in entries:
        removed, kept = remove_scripts(e)
        notes += [f"删除 {len(removed)} 个文件（{e['folder']}）"] + kept
    record.pop("scripts", None)
    record.pop("old_scripts", None)
    return notes


# ---- Daz Studio: the plugin ------------------------------------------------------------------------------------------

def daz_plugins(env):
    if env.daz_plugins:
        return env.daz_plugins
    guard_plugins_redirected(env)
    root = env.registry().get("InstallPath-64") or os.path.join(env.program_files, "DAZ 3D", "DAZStudio6")
    root = os.path.normpath(root)
    if not os.path.isfile(os.path.join(root, "DAZStudio.exe")):
        raise Skipped(f"没有找到 DAZ Studio 6（{root}）")
    return os.path.join(root, "plugins")


def install_plugin(env, package, record):
    src = os.path.join(package, "daz", DLL)
    if not os.path.isfile(src):
        raise Refused(f"发布包里没有 daz\\{DLL}")
    plugins = daz_plugins(env)
    dst = os.path.join(plugins, DLL)
    record["plugin"] = dst
    if os.path.isfile(dst) and sha256(dst) == sha256(src):
        return [f"{dst} 已是这个版本"]
    guard_daz_closed(env)
    try:
        shutil.copyfile(src, dst)
    except PermissionError:
        if env.elevate(f'/c copy /y "{src}" "{dst}"') is None:
            raise Refused("没有得到管理员权限（UAC 被拒绝），插件没有装上") from None
    if not os.path.isfile(dst) or sha256(dst) != sha256(src):
        raise Refused(f"插件没有复制到 {dst}")
    return [f"{dst}（DAZ Studio 下次启动时加载）"]


def uninstall_plugin(env, record):
    dst = os.path.join(daz_plugins(env), DLL)
    if not os.path.isfile(dst):
        record.pop("plugin", None)
        return []
    guard_daz_closed(env)
    try:
        os.remove(dst)
    except PermissionError:
        if env.elevate(f'/c del /f /q "{dst}"') is None:
            raise Refused("没有得到管理员权限（UAC 被拒绝），插件没有删掉") from None
    if os.path.isfile(dst):
        raise Refused(f"{dst} 没有删掉")
    record.pop("plugin", None)
    return [dst]


# ---- Blender ---------------------------------------------------------------------------------------------------------

BLENDER_STATE = ("import bpy, json, os; d = bpy.utils.user_resource('EXTENSIONS', path='user_default'); "
                 "print('FERRY-STATE ' + json.dumps({'enabled': 'bl_ext.user_default." + EXT_ID + "' in "
                 "bpy.context.preferences.addons, 'installed': os.path.isfile(os.path.join(d, '" + EXT_ID +
                 "', 'blender_manifest.toml')), 'folder': d, 'user_data': os.path.join("
                 "bpy.utils.user_resource('EXTENSIONS'), '.user', 'user_default', '" + EXT_ID + "')}))")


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
    # without --factory-startup: the preferences say whether the extension is enabled
    r = env.run([exe, "--background", "--python-expr", BLENDER_STATE], timeout=180,
                environ=env.blender_environ(version))
    for line in r.stdout.splitlines():
        if line.startswith("FERRY-STATE "):
            return json.loads(line[len("FERRY-STATE "):])
    raise Refused(f"读不到 Blender {version[0]}.{version[1]} 的扩展状态：{tail(r)}")


def install_blender(env, package, blenders, record):
    guard_blender_redirected(env)
    zips = sorted(glob.glob(os.path.join(package, "blender", f"{EXT_ID}-*.zip")))
    if not zips:
        raise Refused(f"发布包里没有 blender\\{EXT_ID}-*.zip")
    if not blenders:
        raise Skipped("没有找到 Blender 5.2 或更新的版本；装好 Blender 后再运行一次（或用 --blender 指定）")
    guard_blender_closed(env)
    notes = []
    for v, exe in blenders:
        r = env.run([exe, "--background", "--command", "extension", "install-file", "-r", "user_default", "-e",
                     zips[-1]], environ=env.blender_environ(v))
        state = blender_state(env, v, exe)  # install-file can end with 0 after a failure: look for ourselves
        if not (state["installed"] and state["enabled"]):
            raise Refused(f"Blender {v[0]}.{v[1]} 没装上扩展（{state}）：{tail(r)}")
        record.setdefault("blenders", [])
        if exe not in record["blenders"]:
            record["blenders"].append(exe)
        notes.append(f"Blender {v[0]}.{v[1]}：已安装并启用（{state['folder']}）")
    return notes


def uninstall_blender(env, blenders, record):
    guard_blender_redirected(env)
    guard_blender_closed(env)
    notes = []
    for v, exe in blenders:
        state = blender_state(env, v, exe)
        if state["installed"]:
            r = env.run([exe, "--background", "--command", "extension", "remove", f"user_default.{EXT_ID}"],
                        environ=env.blender_environ(v))
            state = blender_state(env, v, exe)
            if state["installed"]:
                raise Refused(f"Blender {v[0]}.{v[1]} 的扩展没删掉：{tail(r)}")
            notes.append(f"Blender {v[0]}.{v[1]}：已删除")
        if os.path.isdir(state["user_data"]):  # the extension's own user data, if Blender left it
            shutil.rmtree(state["user_data"])
            notes.append(f"Blender {v[0]}.{v[1]}：删除扩展的用户数据 {state['user_data']}")
    record.pop("blenders", None)
    return notes


# ---- the commands ----------------------------------------------------------------------------------------------------

class Report:
    MARKS = {"ok": "✓", "skip": "–", "fail": "✗", "info": " "}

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


def chosen(args):
    skip = set(args.skip.split(",")) if args.skip else set()
    unknown = skip - set(STEPS)
    if unknown:
        raise SystemExit(f"--skip 只认 {','.join(STEPS)}，不认识：{','.join(sorted(unknown))}")
    return [s for s in STEPS if s not in skip]


def install(env, args, package):
    steps = chosen(args)
    version = package_version(package) or "?"
    blenders = find_blenders(env, args.blender or ()) if "blender" in steps else []
    print(f"{NAME} {version} 安装")
    if "scripts" in steps:
        print("  DAZ 脚本：复制进 DAZ Studio 的第一个内容目录的 Scripts\\DazBlenderBridge")
    if "plugin" in steps:
        print("  DAZ 插件：复制进 DAZ Studio 的 plugins 文件夹（需要时会弹出 UAC）")
    if "blender" in steps:
        print("  Blender 扩展装到：" + ("、".join(f"{v[0]}.{v[1]}" for v, _ in blenders) or "（没找到 Blender 5.2+）"))
    if not args.yes and interactive():
        try:
            answer = input("继续吗？[Y/n] ")
        except EOFError:
            answer = "n"
        if answer.strip().lower() not in ("", "y", "yes", "是"):
            print("没有做任何改动。")
            return 1
    record = read_record(env)
    report = Report()
    try:
        if "scripts" in steps:
            report.step("DAZ 脚本", install_scripts, env, package, record)
        if "plugin" in steps:
            report.step("DAZ 插件", install_plugin, env, package, record)
        if "blender" in steps:
            report.step("Blender 扩展", install_blender, env, package, blenders, record)
    finally:
        record.update({"version": version, "installed": time.strftime("%Y-%m-%d %H:%M:%S")})
        write_record(env, record)
    return finish(report, "安装")


def uninstall(env, args):
    steps = chosen(args)
    record = read_record(env)
    report = Report()
    try:
        if "scripts" in steps:
            report.step("DAZ 脚本", uninstall_scripts, env, record)
        if "plugin" in steps:
            report.step("DAZ 插件", uninstall_plugin, env, record)
        if "blender" in steps:
            blenders = find_blenders(env, args.blender or record.get("blenders") or ())
            report.step("Blender 扩展", uninstall_blender, env, blenders, record)
    finally:
        if any(k in record for k in ("scripts", "old_scripts", "plugin", "blenders")):
            write_record(env, record)
        elif os.path.isdir(env.data):
            shutil.rmtree(env.data)
    return finish(report, "卸载")


def status(env, args, package):
    record = read_record(env)
    print(f"安装记录：{record_path(env) if record else '没有'}"
          + (f"，版本 {record.get('version')}，{record.get('installed')}" if record else ""))
    scripts = record.get("scripts")
    if scripts:
        present = [n for n in scripts["files"] if os.path.isfile(os.path.join(scripts["folder"], n))]
        changed = [n for n in present if sha256(os.path.join(scripts["folder"], n)) != scripts["files"][n]]
        print(f"DAZ 脚本：{scripts['folder']}，{len(present)}/{len(scripts['files'])} 个文件在"
              + (f"，改过的：{', '.join(changed)}" if changed else ""))
    else:
        print("DAZ 脚本：没有安装记录")
    try:
        dst = os.path.join(daz_plugins(env), DLL)
        src = os.path.join(package, "daz", DLL)
        same = os.path.isfile(src) and os.path.isfile(dst) and sha256(dst) == sha256(src)
        print(f"DAZ 插件：{'已安装' if os.path.isfile(dst) else '没有安装'}（{dst}）"
              + ("，与发布包里的相同" if same else ""))
    except (Refused, Skipped) as e:
        print(f"DAZ 插件：{e}")
    try:
        guard_blender_redirected(env)
        blenders = find_blenders(env, args.blender or ())
        if not blenders:
            print("Blender：没找到 5.2 或更新的版本")
        for v, exe in blenders:
            try:
                s = blender_state(env, v, exe)
                text = "已安装并启用" if s["installed"] and s["enabled"] else "已安装、没启用" if s["installed"] \
                    else "没有安装"
            except Refused as e:
                text = str(e)
            print(f"Blender {v[0]}.{v[1]}：{text}")
    except Refused as e:
        print(f"Blender：{e}")
    return 0


def finish(report, what):
    failed, skipped = report.count("fail"), report.count("skip")
    if failed:
        print(f"{what}有 {failed} 步没有完成，见上面的 ✗。")
    elif skipped:
        print(f"{what}完成，有 {skipped} 步跳过，见上面的 –；处理后再运行一次。")
    else:
        print(f"{what}完成。" + ("重开 DAZ Studio 和 Blender 后就能用（DAZ：File > Send To；Blender：3D 视图侧栏 > Daz）。"
                                if what == "安装" else ""))
    return 1 if failed else 0


def parse(argv):
    p = argparse.ArgumentParser(prog="install.py", description=f"{NAME} 的安装、卸载和状态。")
    p.add_argument("action", nargs="?", default="install", choices=("install", "uninstall", "status"))
    p.add_argument("--skip", help="跳过这些步骤，逗号分隔：" + ",".join(STEPS))
    p.add_argument("--blender", action="append", help="只处理这个 blender.exe（可写多次）")
    p.add_argument("--package", help="发布包文件夹（默认：install.py 所在的文件夹）")
    p.add_argument("--yes", action="store_true", help="不问，直接做")
    # tests only: keep everything inside temporary folders
    p.add_argument("--data", help=argparse.SUPPRESS)
    p.add_argument("--content-dir", help=argparse.SUPPRESS)
    p.add_argument("--daz-plugins", help=argparse.SUPPRESS)
    p.add_argument("--program-files", help=argparse.SUPPRESS)
    return p.parse_args(argv)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None and not stream.isatty():  # piped (tests): UTF-8 whatever the code page
            reconfigure(encoding="utf-8", errors="replace")
    args = parse(argv)
    env = Env(data=args.data, program_files=args.program_files, content_dir=args.content_dir,
              daz_plugins=args.daz_plugins)
    package = os.path.abspath(args.package or os.path.dirname(os.path.abspath(__file__)))
    if args.action == "install":
        return install(env, args, package)
    if args.action == "uninstall":
        return uninstall(env, args)
    return status(env, args, package)


if __name__ == "__main__":
    sys.exit(main())
