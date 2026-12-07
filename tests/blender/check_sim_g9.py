"""Plan item 10.3 acceptance, Blender side: import the package of a tests/daz/sim_g9.dsa run (Genesis 9 and the dForce
LVA Shirt, 60 frames simulated in Daz) and compare with what Daz showed (truth/frame-<f>.json).

Run: python -I tools/blender_run.py tests/blender/check_sim_g9.py -- --run work/daz-runs/<time>-Sim
Checks (tolerance 0.01 mm = 0.001 cm):
  1. the Daz run: no errors; the exports kept every key, the current time and the simulation; pkg-sim carries one
     vertex cache (the shirt's, every frame of the play range), pkg-nosim none; Send to Blender.dsa (no dialog) wrote
     pkg-sim's object and cache files;
  2. pkg-sim imported: the shirt plays its cache (a Mesh Cache modifier first, its armature off), every vertex within
     0.001 cm of Daz at every frame of the play range; the rest of the family at the frames Daz recorded;
  3. negative controls, each off by more than 10 times the tolerance somewhere in the play range: pkg-nosim (the
     shirt as the pose gives it) and the cache one frame late; the simulation did not blow up (the shirt within 30 cm
     of the posed one).
Records export, simulation and import times, package and cache sizes and playback speed.
Writes sim-check-<version>.json into the run folder.
"""

import json
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import package, pointcache  # noqa: E402

TOL_CM = 1e-3
NEGATIVE = 10 * TOL_CM
STABLE_CM = 30.0  # the simulated shirt within this of the posed one at every frame


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def chunk(flat):
    return [flat[i:i + 3] for i in range(0, len(flat), 3)]


def folder_size(path):
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, files in os.walk(path) for f in files)


def same_files(a, b, sub):
    """The files under `sub` of two packages are byte for byte the same."""
    a, b = os.path.join(a, sub), os.path.join(b, sub)
    if not (os.path.isdir(a) and os.path.isdir(b)) or sorted(os.listdir(a)) != sorted(os.listdir(b)):
        return False
    for name in os.listdir(a):
        with open(os.path.join(a, name), "rb") as fa, open(os.path.join(b, name), "rb") as fb:
            if fa.read() != fb.read():
                return False
    return True


class Scene:
    """An imported package: the Blender objects of its figures, at base resolution."""

    def __init__(self, folder, **options):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        t = time.monotonic()
        self.report = self.importer.import_package(folder, bpy.context, **options)
        self.seconds = time.monotonic() - t
        self.pkg = package.read_package(folder)
        self.objects = {r["id"]: bpy.data.objects[self.report["objects"][r["id"]]["object"]]
                        for r in self.pkg.object_list() if r["type"] == "figure" and r["id"] in self.report["objects"]}
        for o in self.objects.values():  # base resolution, as Daz's cached geometry is read
            for m in o.modifiers:
                if m.type == "SUBSURF":
                    m.show_viewport = False

    def error(self, frame, truth, ids, blender_frame=None):
        """(largest vertex error in cm, object) at a frame over the objects `ids`."""
        bpy.context.scene.frame_set(frame if blender_frame is None else blender_frame)
        worst = (0.0, None)
        for oid in ids:
            o, flat = self.objects.get(oid), truth["vertices"].get(oid)
            if o is None or flat is None or len(flat) != 3 * len(o.data.vertices):
                return float("inf"), f"vertices of {oid}"
            e = max_error(evaluated_vertices(o), chunk(flat))
            if e > worst[0]:
                worst = (e, oid)
        return worst

    def worst(self, truth, ids_at, shift=0):
        """{frame: error} and the largest (error, where) over every truth frame (`shift`: Blender frame f + shift)."""
        rows, worst = {}, (0.0, None)
        for f in sorted(truth):
            e = self.error(f, truth[f], ids_at(f), f + shift)
            rows[f] = e[0]
            if e[0] > worst[0]:
                worst = (e[0], f"{e[1]}@{f}")
        return rows, worst


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    daz = load(os.path.join(run, "result.json"))
    tl = daz["info"]["timeline"]
    shirt = tl["shirt"]
    frames = list(range(tl["first"], tl["last"] + 1))
    truth = {f: load(os.path.join(run, "truth", f"frame-{f}.json")) for f in frames}
    family = daz["info"]["family"]

    def ids_at(f):
        return family if f in tl["familyFrames"] else [shirt]

    version = bpy.app.version_string
    checks, info = {}, {"blender": version}

    # --- the Daz run
    exports = daz["exports"]
    unchanged = daz["info"].get("unchanged", {})
    info["daz"] = {"unchanged": unchanged, "simulate_ms": daz["info"].get("simulateMs"),
                   "frames_to_simulate": daz["info"].get("framesToSimulate"), "lods": daz["info"].get("lods"),
                   "shirt": daz["info"].get("shirt"), "timings": daz["timings"],
                   "exports": {k: {"timings": v["timings"], "warnings": v["warnings"], "animation": v.get("animation")}
                               for k, v in exports.items() if v}}
    checks["daz_run"] = bool(daz["ok"]) and not daz["errors"]
    checks["daz_keys_time_simulation_kept"] = bool(unchanged.get("keys") and unchanged.get("time")
                                                   and unchanged.get("simulation"))
    sim_pkg, nosim_pkg = os.path.join(run, "pkg-sim"), os.path.join(run, "pkg-nosim")
    cached = {r["id"]: r["cache"] for r in package.read_package(sim_pkg).object_list() if r.get("cache")}
    checks["one_cache"] = list(cached) == [shirt] and cached[shirt]["frame_count"] == len(frames) and \
        (exports["sim"]["animation"] or {}).get("caches") == 1 and \
        not [w for w in exports["sim"]["warnings"] if "simulation results not exported" in w]
    checks["nosim_no_cache"] = not [r for r in package.read_package(nosim_pkg).object_list() if r.get("cache")] and \
        not (exports["nosim"]["animation"] or {}).get("caches")
    checks["menu_script_package"] = all(same_files(sim_pkg, os.path.join(run, "pkg-action"), sub)
                                        for sub in ("objects", pointcache.CACHE_DIR))
    cache_file = os.path.join(sim_pkg, pointcache.file_name(shirt))
    info["sizes"] = {"pkg_sim_bytes": folder_size(sim_pkg), "pkg_nosim_bytes": folder_size(nosim_pkg),
                     "cache_bytes": os.path.getsize(cache_file) if os.path.exists(cache_file) else None,
                     "shirt_vertices": (daz["info"].get("shirt") or {}).get("vertices"), "frames": len(frames)}

    # --- pkg-sim imported
    s = Scene(sim_pkg)
    scene = bpy.context.scene
    info["import"] = {"seconds": s.seconds, "caches": s.report["animation"]["caches"],
                      "warnings": s.report["warnings"], "timings": s.report["timings"]}
    mesh = s.objects[shirt]
    mods = list(mesh.modifiers)
    info["shirt_modifiers"] = [(m.name, m.type, m.show_viewport) for m in mods]
    checks["shirt_plays_cache"] = [c["object"] for c in s.report["animation"]["caches"]] == [mesh.name] and \
        mods[0].type == "MESH_CACHE" and \
        all(not m.show_viewport and not m.show_render for m in mods if m.type == "ARMATURE") and \
        not [o for oid, o in s.objects.items() if oid != shirt and any(m.type == "MESH_CACHE" for m in o.modifiers)]
    rows, worst = s.worst(truth, ids_at)
    info["frames_error_cm"], info["worst"] = rows, worst
    for f in sorted(rows):
        print(f"frame {f:2d} {rows[f]:.6f}")
    checks["every_frame"] = len(rows) == len(frames) and worst[0] <= TOL_CM

    t = time.monotonic()
    for f in frames:
        scene.frame_set(f)
    info["playback_fps"] = len(frames) / (time.monotonic() - t)

    # --- negative controls
    cache = mods[0]
    cache.frame_start -= 1.0  # one frame late
    _, late = s.worst({f: truth[f] for f in frames[1:]}, lambda f: [shirt])
    cache.frame_start += 1.0
    info["negative_one_frame_late"] = late
    checks["negative_one_frame_late"] = late[0] > NEGATIVE
    checks["after_negatives"] = s.error(tl["last"], truth[tl["last"]], family)[0] <= TOL_CM

    n = Scene(nosim_pkg)
    rows_n, worst_n = n.worst(truth, lambda f: [shirt])
    family_n = max(n.error(f, truth[f], [i for i in family if i != shirt])[0] for f in tl["familyFrames"])
    info["negative_no_simulation"] = {"worst": worst_n, "frames_error_cm": rows_n, "rest_of_family_cm": family_n,
                                      "seconds": n.seconds}
    checks["negative_no_simulation"] = worst_n[0] > NEGATIVE and not n.report["animation"]["caches"]
    # the scene itself: the simulated shirt stays near the posed one (a blown-up simulation is no test)
    checks["simulation_stable"] = worst_n[0] < STABLE_CM
    checks["nosim_rest_of_family"] = family_n <= TOL_CM

    result = {"ok": all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(args["result"], result)
    _ext.write_result(os.path.join(run, f"sim-check-{version}.json"), result)
    print(json.dumps(checks))
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
