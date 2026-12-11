# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 11 acceptances 3-5, live: the release zip installed, used and removed as docs/安装与使用.md says
(unzip, install.cmd, install.cmd status, use, uninstall.cmd), with every location redirected into
work/release-runs/<time>/ so nothing reaches the user's real Daz Studio content, plugins folder or Blender profiles.

Run: python -I tests/accept_release.py [--zip <release zip>] [--g9 <package folder>] [--no-daz]
                                        [--upgrade-from <older release zip>]
(--g9 defaults to the newest live G9 package, pkg-sim else pkg-anim, in the repository's format version)
(heavy: Blender 5.2 and 5.3 several times, then one isolated Daz for the menu check and one for the G9 round trip)

1. The zip matches its .sha256 and is unzipped into <run>/pkg.
   With --upgrade-from (plan item 24 acceptance 3): the older release is unzipped into <run>/old and installed the
   same way first, and each profile's extension preferences are set (tests/blender/ext_prefs.py).
2. install.cmd --data/--content-dir/--daz-plugins into <run>, BLENDER_USER_RESOURCES=<run>/blender (one profile per
   version, as the installer's test mode lays them out); install.cmd status shows each Blender with the extension on.
   After an older release: each profile holds one copy of the extension, at the new version, enabled, with the
   preferences set before; the record states the new version.
3. Acceptance 3, per Blender version: the installed extension (enabled by the preferences the installer wrote, loaded
   from the profile) imports a G9 package; the repository's extension imports it in a throwaway profile; the meshes,
   materials, shape keys and evaluated vertex positions at the first and last frame must be identical.
4. Acceptance 4 (unless --no-daz; needs the release's DLL in Daz's plugins folder): tests/menu_actions.py with the
   installed content directory, then tests/link_g9.py --installed (Daz scripts from that content directory, the plugin
   loading what Blender sends, Blender with the installed extension).
5. uninstall.cmd: the scripts, the DLL in <run>/plugins, each profile's extension and its user data, and the record
   are gone. The user's real locations (first content directory's Scripts/DazBlenderBridge, %LOCALAPPDATA%\\Ferry,
   the real Blender profiles' extension folders) are compared before and after.
Exit code 0 = all passed; 1 = a check failed; 2 = Daz Studio or Blender is open (never closed here), a part is
missing, or (without --no-daz) Ferry's scripts are installed in the real content directories (tests/_real_daz.py),
checked before anything is installed.
"""

import datetime
import glob
import hashlib
import json
import os
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _real_daz  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSIONS = ("5.2", "5.3")
EXT_ID = "dbb_bridge"
DLL = "dsp_DazBlenderBridge.dll"
INSTALLED_DLL = os.path.join(r"C:\Program Files\DAZ 3D\DAZStudio6\plugins", DLL)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def running():
    r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True)
    names = {line.split('","')[0].strip('"').lower() for line in r.stdout.splitlines() if line.startswith('"')}
    return sorted(names & {"dazstudio.exe", "blender.exe"})


def real_state():
    """What the user's real setup holds where an unredirected installer would write: listings, never contents."""
    import winreg
    state = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\DAZ\Studio6") as key:
            first = winreg.QueryValueEx(key, "ContentDir0")[0]
    except OSError:
        first = None
    scripts = os.path.join(first, "Scripts", "DazBlenderBridge") if first else None
    state["content_scripts"] = sorted(os.listdir(scripts)) if scripts and os.path.isdir(scripts) else None
    local = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Ferry")
    state["local_ferry"] = os.path.isdir(local)
    appdata = os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")
    for v in VERSIONS:
        repo = os.path.join(appdata, v, "extensions", "user_default")
        state[f"blender_{v}_extensions"] = sorted(os.listdir(repo)) if os.path.isdir(repo) else None
        prefs = os.path.join(appdata, v, "config", "userpref.blend")
        state[f"blender_{v}_userpref"] = digest(prefs) if os.path.isfile(prefs) else None
    state["program_files_dll"] = digest(INSTALLED_DLL) if os.path.isfile(INSTALLED_DLL) else None
    return state


def run_cmd(pkg, script, args, env, log):
    r = subprocess.run(["cmd", "/c", os.path.join(pkg, script), *args], capture_output=True, env=env,
                       stdin=subprocess.DEVNULL, timeout=1800)
    out = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    with open(log, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"-- {script} {' '.join(args[:1])}: exit {r.returncode}\n{out.strip()}")
    return r.returncode, out


def blender_dump(version, package, prefix, profiles=None):
    env = dict(os.environ)
    env.pop("DBB_BLENDER_PROFILES", None)
    if profiles:
        env["DBB_BLENDER_PROFILES"] = profiles
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "blender_run.py"), "--version", version,
                        os.path.join(ROOT, "tests", "blender", "import_dump.py"), "--", "--package", package,
                        "--out", prefix], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    print(r.stdout[-2500:])
    info = None
    if os.path.isfile(prefix + ".json"):
        with open(prefix + ".json", encoding="utf-8") as f:
            info = json.load(f)
    return r.returncode, info


def ext_prefs(version, profiles, out, set_dir=None):
    """(exit code, what tests/blender/ext_prefs.py reports) for the extension installed in profiles/<version>."""
    env = dict(os.environ, DBB_BLENDER_PROFILES=profiles)
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "blender_run.py"), "--version", version,
                        os.path.join(ROOT, "tests", "blender", "ext_prefs.py"), "--", "--out", out,
                        *(["--set", set_dir] if set_dir else [])], cwd=ROOT, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print(r.stdout[-1500:])
    if not os.path.isfile(out):
        return r.returncode, None
    with open(out, encoding="utf-8") as f:
        return r.returncode, json.load(f)


def same_path(a, b):
    return bool(a) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def compare_dumps(a_prefix, a, b_prefix, b):
    """(identical, detail)"""
    import array
    if a is None or b is None:
        return False, "a dump is missing"
    if a["objects"] != b["objects"] or a["frames"] != b["frames"]:
        return False, "objects, materials, shape keys or frames differ"
    va, vb = array.array("f"), array.array("f")
    with open(a_prefix + ".bin", "rb") as f:
        va.frombytes(f.read())
    with open(b_prefix + ".bin", "rb") as f:
        vb.frombytes(f.read())
    if len(va) != len(vb):
        return False, f"{len(va)} vs {len(vb)} values"
    worst = max((abs(x - y) for x, y in zip(va, vb)), default=0.0)
    return worst == 0.0, f"{len(a['objects'])} objects, {len(va) // 3} positions, max difference {worst}"


def newest(pattern):
    found = sorted(glob.glob(pattern), key=os.path.getmtime)
    return found[-1] if found else None


def default_g9():
    """The newest G9 package of a live run (dForce simulation, else animation) in the repository's format version: an
    older one the release cannot read."""
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from dbb_format import schema
    for pattern in (os.path.join("*-Sim*", "pkg-sim"), os.path.join("*-Anim*", "pkg-anim")):
        found = sorted(glob.glob(os.path.join(ROOT, "work", "daz-runs", pattern, "manifest.json")),
                       key=os.path.getmtime, reverse=True)
        for path in found:
            with open(path, encoding="utf-8") as f:
                if json.load(f).get("format_version") == schema.FORMAT_VERSION:
                    return os.path.dirname(path)
    return ""


def main(argv):
    opt = lambda name: argv[argv.index(name) + 1] if name in argv else None  # noqa: E731
    busy = running()
    if busy:
        print(f"{', '.join(busy)} running: close it first (this test never closes Daz Studio or Blender)")
        return 2
    real = [] if "--no-daz" in argv else _real_daz.ferry_scripts()
    if real:
        print(_real_daz.refusal(real))
        return 2
    zip_path = os.path.abspath(opt("--zip") or newest(os.path.join(ROOT, "release", "Ferry-*.zip")) or "")
    g9 = os.path.abspath(opt("--g9") or default_g9())
    if not os.path.isfile(zip_path) or not os.path.isfile(os.path.join(g9, "manifest.json")):
        print(f"need a release zip ({zip_path or 'none'}; python -I tools/build_release.py) and a G9 package ({g9})")
        return 2
    old_zip = opt("--upgrade-from")
    old_zip = os.path.abspath(old_zip) if old_zip else None
    if old_zip and not os.path.isfile(old_zip):
        print(f"no older release zip at {old_zip}")
        return 2
    run = os.path.join(ROOT, "work", "release-runs", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    os.makedirs(run)
    print(f"release run: {run}\nzip: {zip_path}\nG9 package: {g9}")
    checks, info = {}, {"zip": zip_path, "g9": g9}
    real_before = real_state()

    # 1. the zip and its checksum, unzipped as a user would
    with open(zip_path + ".sha256", encoding="utf-8") as f:
        checks["zip_matches_sha256"] = f.read().split()[0] == digest(zip_path)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(os.path.join(run, "pkg"))
    pkg = glob.glob(os.path.join(run, "pkg", "Ferry-*"))[0]

    # 2. install.cmd and install.cmd status, redirected
    content, plugins, profiles, data = (os.path.join(run, n) for n in ("content", "plugins", "blender", "data"))
    for d in (content, plugins, profiles):
        os.makedirs(d)
    redirect = ["--data", data, "--content-dir", content, "--daz-plugins", plugins]
    env = dict(os.environ, FERRY_NO_PAUSE="1", BLENDER_USER_RESOURCES=profiles)
    marker = os.path.join(run, "prefs-content-dir")
    if old_zip:  # plan item 24 acceptance 3: the older release first, its preferences set
        with zipfile.ZipFile(old_zip) as z:
            z.extractall(os.path.join(run, "old"))
        old_pkg = glob.glob(os.path.join(run, "old", "Ferry-*"))[0]
        with open(os.path.join(old_pkg, "VERSION"), encoding="utf-8") as f:
            old_version = f.read().strip()
        info["upgrade_from"] = f"{old_zip} ({old_version})"
        code, out = run_cmd(old_pkg, "install.cmd", ["--yes", *redirect], env, os.path.join(run, "install-old.txt"))
        checks["old_install_exit_0"] = code == 0
        for v in VERSIONS:
            tag = v.replace(".", "")
            code, before = ext_prefs(v, profiles, os.path.join(run, f"prefs-old-{tag}.json"), marker)
            info[f"blender_{tag}_before_upgrade"] = before
            checks[f"blender_{tag}_old_prefs_set"] = code == 0 and bool(before) and \
                before.get("version") == old_version and same_path(before.get("content_dir"), marker) and \
                before.get("listen_for_daz") is False
    code, out = run_cmd(pkg, "install.cmd", ["--yes", *redirect], env, os.path.join(run, "install.txt"))
    checks["install_exit_0"] = code == 0
    checks["install_all_steps_done"] = all(f"✓ {s}" in out for s in ("DAZ 脚本", "DAZ 插件", "Blender 扩展"))
    scripts = os.path.join(content, "Scripts", "DazBlenderBridge")
    shipped = sorted(os.listdir(os.path.join(pkg, "Content", "Scripts", "DazBlenderBridge")))
    checks["scripts_in_content_dir"] = os.path.isdir(scripts) and sorted(os.listdir(scripts)) == shipped
    checks["dll_in_plugins"] = os.path.isfile(os.path.join(plugins, DLL)) and \
        digest(os.path.join(plugins, DLL)) == digest(os.path.join(pkg, "daz", DLL))
    code, out = run_cmd(pkg, "install.cmd", ["status", *redirect], env, os.path.join(run, "status.txt"))
    checks["status_shows_each_blender_enabled"] = code == 0 and all(f"Blender {v}：已安装并启用" in out for v in VERSIONS)
    if old_zip:
        with open(os.path.join(pkg, "VERSION"), encoding="utf-8") as f:
            new_version = f.read().strip()
        try:
            with open(os.path.join(data, "install.json"), encoding="utf-8") as f:
                record = json.load(f)
        except (OSError, ValueError):
            record = {}
        checks["record_has_new_version"] = record.get("version") == new_version
        shipped_dir = os.path.join(pkg, "Content", "Scripts", "DazBlenderBridge")
        checks["scripts_are_the_new_ones"] = os.path.isdir(scripts) and all(
            digest(os.path.join(scripts, n)) == digest(os.path.join(shipped_dir, n)) for n in shipped)
        for v in VERSIONS:
            tag = v.replace(".", "")
            code, after = ext_prefs(v, profiles, os.path.join(run, f"prefs-new-{tag}.json"))
            info[f"blender_{tag}_after_upgrade"] = after
            checks[f"blender_{tag}_upgraded_in_place"] = code == 0 and bool(after) and after.get("enabled") and \
                after.get("version") == new_version and after.get("copies") == 1
            checks[f"blender_{tag}_prefs_kept"] = bool(after) and same_path(after.get("content_dir"), marker) and \
                after.get("listen_for_daz") is False

    # 3. acceptance 3: the installed extension imports exactly as the repository's
    for v in VERSIONS:
        tag = v.replace(".", "")
        code_i, inst = blender_dump(v, g9, os.path.join(run, f"dump-installed-{tag}"), profiles)
        code_r, repo = blender_dump(v, g9, os.path.join(run, f"dump-repo-{tag}"))
        checks[f"blender_{tag}_installed_enabled_at_start"] = bool(inst and inst["enabled_at_start"])
        checks[f"blender_{tag}_installed_loaded_from_profile"] = bool(inst) and os.path.normcase(
            inst["loaded_from"]).startswith(os.path.normcase(os.path.join(profiles, v)))
        same, detail = compare_dumps(os.path.join(run, f"dump-installed-{tag}"), inst,
                                     os.path.join(run, f"dump-repo-{tag}"), repo)
        checks[f"blender_{tag}_import_identical_to_repository"] = code_i == 0 and code_r == 0 and same
        info[f"blender_{tag}_compare"] = detail
        print(f"Blender {v}: {detail}")

    # 4. acceptance 4: the menu and the G9 round trip with the installed files only
    if "--no-daz" not in argv:
        dll_ok = os.path.isfile(INSTALLED_DLL) and digest(INSTALLED_DLL) == digest(os.path.join(pkg, "daz", DLL))
        checks["release_dll_is_the_installed_one"] = dll_ok
        if dll_ok:
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tests", "menu_actions.py"),
                                "--content", content], cwd=ROOT)
            checks["daz_menu_items"] = r.returncode == 0
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tests", "link_g9.py"),
                                "--installed", content, "--profiles", profiles], cwd=ROOT)
            checks["daz_g9_round_trip_installed"] = r.returncode == 0

    # 5. uninstall.cmd
    code, out = run_cmd(pkg, "uninstall.cmd", redirect, env, os.path.join(run, "uninstall.txt"))
    checks["uninstall_exit_0"] = code == 0
    checks["scripts_removed"] = not os.path.exists(scripts)
    checks["dll_removed"] = not os.path.exists(os.path.join(plugins, DLL))
    for v in VERSIONS:
        ext = os.path.join(profiles, v, "extensions")
        checks[f"blender_{v.replace('.', '')}_extension_removed"] = not os.path.exists(
            os.path.join(ext, "user_default", EXT_ID)) and not os.path.exists(
            os.path.join(ext, ".user", "user_default", EXT_ID))
    checks["record_removed"] = not os.path.exists(data)
    real_after = real_state()
    checks["real_setup_unchanged"] = real_before == real_after
    info["real_before"], info["real_after"] = real_before, real_after

    failed = [k for k, ok in checks.items() if not ok]
    for k, ok in checks.items():
        print(("ok   " if ok else "FAIL ") + k)
    with open(os.path.join(run, "checks.json"), "w", encoding="utf-8") as f:
        json.dump({"checks": checks, "info": info}, f, ensure_ascii=False, indent=1)
    print("all passed" if not failed else f"{len(failed)} failed: {', '.join(failed)}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
