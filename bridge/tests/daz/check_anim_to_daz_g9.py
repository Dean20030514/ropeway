# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 10.2 acceptance: what Daz shows after loading Blender's animated packages, frame by frame, against what
Blender evaluated (tests/blender/anim_to_daz_g9.py, tests/daz/anim_to_daz_g9.dsa).

Usage: python -I tests/daz/check_anim_to_daz_g9.py <anim_to_daz_g9.dsa run> [<its plugin run>]
For each combination file of the run (Blender 5.2 and 5.3):
  - native, driver-rig, rigify: 12 or more frames, every one within 0.001 cm (vertices, bone points), morph and
    driven values within 0.001, the sliders' own values within 1e-6; the load reports no failure and no warning;
    Daz's time step is 4800 / fps, its animation and play ranges are the package's frames and its current time the
    package's current frame; every keyed property has one linear key at each frame time of the range; the loader keyed
    as many properties as it reports and set locked channels;
  - static: within the same tolerances, no timeline in the load's result, Daz's timeline as before the load;
  - a package without the figure node (Blender's armature object did not move) leaves the figure's keys as they
    were (the run then puts the figure at rest), and one such load followed one that keyed the figure;
  - limits: the head's Y rotation listed as held by its limits from the first frame its preset value passes them
    (and nothing else listed); the frames before it match, the last frame does not;
  - the native preset keyed with raw value = preset value, as a double click keys it (first file): every frame as
    above (plan item 17.2: the preset holds own values);
  - negative controls, more than 10 times the tolerance off at every frame: each native frame in Daz against
    Blender's next frame; the native preset of what Blender showed (the exporter before plan item 17.2) keyed the same
    way (first file).
The mailbox without the plugin (the first file's request, Load from Blender): the reply is ok and names the frames,
nothing is left waiting, the timeline and keys as above, every frame as native's. With the plugin run: the same for
the request the plugin loaded.
Exit code 0 = all passed. Writes anim-check.json into the run.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "src"))
from check_sliders_g9 import NEGATIVE, TOL, TOL_OWN, compare  # noqa: E402
from _support import load_json as load  # noqa: E402  (check_sliders_g9 put tests/ on sys.path)
from dbb_format import dson, package  # noqa: E402

MIN_FRAMES = 12
TICKS = 4800
LOADER_TOL = 1e-4  # dbb_import.js TOLERANCE
HEAD_Y = "/head:?rotation/y/value"


def skeletons_of(data):
    out = {}
    for name in sorted({e["package"] for e in data["combos"]}):
        pkg = package.read_package(os.path.join(data["run"], name))
        out[name] = {f"{o['id']}/{b['name']}": b for o in pkg.object_list() if o["type"] == "figure"
                     for b in o["skeleton"]}
    return out


def rows_for(entries, folder, prefix, data, skeletons, shift=0):
    """One row per frame: Daz's record <prefix>-f<frame> against Blender's entry `shift` frames later."""
    by_frame = {e["frame"]: e for e in entries}
    rows = []
    for e in entries:
        f = e["frame"]
        blender = by_frame.get(f + shift)
        if blender is None:
            continue
        path = os.path.join(folder, f"{prefix}-f{f:03d}.json")
        if not os.path.isfile(path):
            rows.append({"frame": f, "missing": [f"no Daz record {os.path.basename(path)}"], "geo": float("inf"),
                         "value": float("inf"), "own": float("inf")})
            continue
        c = compare(blender, load(path), data["run"], data, skeletons)
        vert = max(c["vertex_cm"].values()) if c["vertex_cm"] else float("inf")
        where = c["bone_where"] if c["bone_cm"] >= vert else max(c["vertex_cm"], key=c["vertex_cm"].get)
        rows.append({"frame": f, "geo": max(vert, c["bone_cm"]), "geo_where": where, "vertex_cm": vert,
                     "bone_cm": c["bone_cm"],
                     "bone_where": c["bone_where"], "value": c["value"], "value_where": c["value_where"],
                     "own": c["own"], "own_where": c["own_where"], "missing": c["missing"][:5]})
    return rows


def passes(row):
    return not row["missing"] and row["geo"] <= TOL and row["value"] <= TOL and row["own"] <= TOL_OWN


def timeline_ok(rec, tl):
    step = round(TICKS / tl["fps"])
    start, end = tl["start_frame"] * step, (tl["start_frame"] + tl["frame_count"] - 1) * step
    a = rec["after"]
    return a["step"] == step and a["anim"] == [start, end] and a["play"] == [start, end] \
        and a["time"] == tl["current_frame"] * step


def loader_timeline_ok(got, tl):
    return got is not None and abs(got["fps"] - tl["fps"]) < 1e-9 and all(
        got[k] == tl[k] for k in ("start_frame", "frame_count", "current_frame"))


def keys_ok(rec, pose):
    k = rec.get("keys") or {}
    return (not k.get("missing") and not k.get("wrongCount") and not k.get("notLinear") and k.get("keyed", 0) > 0
            and (pose is None or (k["keyed"] == pose["changed"] and pose["keys"] == pose["changed"] * pose["frames"])))


def summary(rows):
    worst = max(rows, key=lambda r: r["geo"]) if rows else None
    return {"frames": len(rows), "passed": sum(passes(r) for r in rows),
            "worst_geo_cm": worst and worst["geo"], "worst_frame": worst and worst["frame"],
            "worst_where": worst and worst.get("geo_where"),
            "worst_value": max((r["value"] for r in rows), default=None),
            "worst_own": max((r["own"] for r in rows), default=None),
            "min_geo_cm": min((r["geo"] for r in rows), default=None)}


def main():
    if len(sys.argv) not in (2, 3):
        print(__doc__)
        return 2
    run = sys.argv[1]
    plugin_run = sys.argv[2] if len(sys.argv) == 3 else None
    job = load(os.path.join(run, "job.json"))
    result = load(os.path.join(run, "result.json"))
    checks = {"daz_run_without_errors": result["ok"] and not result["errors"]}
    report = {"errors": result["errors"], "info": result["info"], "files": {}}
    loads = result["loads"]
    first = None
    for ci, path in enumerate(job["combos"]):
        base = os.path.basename(path)[:-len(".json")]
        data = load(path)
        skeletons = skeletons_of(data)
        folder = os.path.join(run, "ds-" + base)
        file_report = {}
        if ci == 0:
            first = (data, skeletons)
        checks[f"{base}_blender_checks"] = all(data["checks"].values())
        for sc in data["scenarios"]:
            label = sc["label"]
            rec = loads.get(f"{base}/{label}")
            entries = [e for e in data["combos"] if e["mode"] == label]
            if rec is None:
                checks[f"{base}_{label}_loaded"] = False
                continue
            pose = rec["poses"][0] if rec["poses"] else None
            item = {"load": {k: rec.get(k) for k in ("ok", "timeline", "warningCount", "warnings", "ms", "before",
                                                     "after", "keys", "headLimits")}, "pose": pose}
            if sc["expect"] == "static":
                rows = []
                for e in entries:
                    c = compare(e, load(os.path.join(folder, label + ".json")), data["run"], data, skeletons)
                    vert = max(c["vertex_cm"].values()) if c["vertex_cm"] else float("inf")
                    rows.append({"frame": e["frame"], "geo": max(vert, c["bone_cm"]), "value": c["value"],
                                 "own": c["own"], "missing": c["missing"][:5], "bone_where": c["bone_where"],
                                 "value_where": c["value_where"], "own_where": c["own_where"]})
                checks[f"{base}_static_matches"] = len(rows) == 1 and passes(rows[0])
                checks[f"{base}_static_keeps_timeline"] = rec["ok"] and not rec["warningCount"] \
                    and rec["timeline"] is None and rec["before"] == rec["after"] and pose is not None \
                    and pose.get("frames") is None and pose["sliders"] == sc["sliders"]
                item["rows"] = rows
            elif sc["expect"] == "pass":
                rows = rows_for(entries, folder, label, data, skeletons)
                tl = sc["timeline"]
                checks[f"{base}_{label}_frames_match"] = len(rows) >= MIN_FRAMES and all(passes(r) for r in rows)
                checks[f"{base}_{label}_load_clean"] = rec["ok"] and not rec["warningCount"] and pose is not None \
                    and pose["frames"] == tl["frame_count"] and pose["sliders"] == sc["sliders"] \
                    and not pose["blocked"]
                checks[f"{base}_{label}_timeline"] = timeline_ok(rec, tl) and loader_timeline_ok(rec["timeline"], tl)
                checks[f"{base}_{label}_keys"] = keys_ok(rec, pose)
                checks[f"{base}_{label}_locked_channels_set"] = pose is not None and pose["unlocked"] > 0
                item["summary"] = summary(rows)
                item["rows"] = [r for r in rows if not passes(r)][:5]
                if label == "native":
                    off = rows_for(entries, folder, label, data, skeletons, shift=1)
                    checks[f"{base}_negative_one_frame_off"] = len(off) >= MIN_FRAMES - 1 \
                        and all(r["geo"] > NEGATIVE for r in off)
                    item["one_frame_off"] = summary(off)
                    if ci == 0:
                        # plan item 17.2: the preset keyed as a double click keys it shows Blender's frames
                        naive = rows_for(entries, folder, label + "-naive", data, skeletons)
                        checks["direct_preset_frames"] = len(naive) >= MIN_FRAMES and all(passes(r) for r in naive)
                        item["direct_preset"] = summary(naive)
                        old = rows_for(entries, folder, label + "-naive-shown", data, skeletons)
                        checks["negative_shown_values_preset"] = (
                            len(old) >= MIN_FRAMES and all(r["geo"] > NEGATIVE for r in old)
                            and (rec.get("naiveShown") or {}).get("shown", 0) > 0)
                        item["shown_values_preset"] = summary(old)
            elif sc["expect"] == "limits":
                rows = rows_for(entries, folder, label, data, skeletons)
                lim = rec.get("headLimits") or {}
                duf = dson.read_dson(next(a["path"] for a in load(sc["manifest"])["assets"] if a["type"] == "pose"))
                anim = next(a for a in duf["scene"]["animations"] if a["url"].endswith(HEAD_Y))
                fps = sc["timeline"]["fps"]
                values = {round(t * fps): v for t, v in anim["keys"]}
                over = [f for f in sorted(values) if lim and (values[f] > lim["max"] + LOADER_TOL
                                                               or values[f] < lim["min"] - LOADER_TOL)]
                expected = over[0] if over else None
                blocked = pose["blocked"] if pose else []
                before = [r for r in rows if expected is not None and r["frame"] < expected]
                last = rows[-1] if rows else None
                checks[f"{base}_limits_listed"] = bool(lim.get("clamped")) and expected is not None \
                    and len(blocked) == 1 and blocked[0]["channel"].endswith(HEAD_Y) \
                    and blocked[0]["frame"] == expected and blocked[0]["limited"] \
                    and blocked[0]["frames"] == len(over) and rec["warningCount"] == 1
                checks[f"{base}_limits_frames_before_match"] = len(before) >= 3 and all(passes(r) for r in before)
                checks[f"{base}_limits_last_frame_differs"] = last is not None and last["geo"] > NEGATIVE
                checks[f"{base}_limits_timeline"] = timeline_ok(rec, sc["timeline"]) and keys_ok(rec, pose)
                item.update({"expected_frame": expected, "head_limits": lim, "head_values": values,
                             "blocked": blocked, "summary": summary(rows),
                             "rows": [r for r in rows if not passes(r)][:3]})
            file_report[label] = item
            print(f"{base} {label:11s} " + json.dumps(item.get("summary") or [
                {k: r[k] for k in ("geo", "value", "own")} for r in item.get("rows", [])]))
        report["files"][base] = file_report

    # a preset without the figure node (Blender's armature object did not move) leaves the figure's keys alone; at
    # least one such load came after one that keyed the figure, so the check is not empty
    still = [rec for rec in loads.values() if rec.get("movesFigure") is False]
    checks["figure_keys_left_alone"] = bool(still) and all(r["figureKept"] and r["figureAtRest"] for r in still) \
        and any(r["figureHadKeys"] for r in still)
    report["figure_left_alone"] = {"loads": len(still), "had_keys": sum(1 for r in still if r["figureHadKeys"])}

    # the mailbox: Load from Blender without the plugin; the plugin run
    def mailbox_check(name, rec, folder, prefix):
        data, skeletons = first
        native = next(sc for sc in data["scenarios"] if sc["label"] == data["mailbox"]["scenario"])
        entries = [e for e in data["combos"] if e["mode"] == native["label"]]
        reply = rec.get("reply") or {}
        rows = rows_for(entries, folder, prefix, data, skeletons)
        checks[f"{name}_reply"] = bool(reply.get("ok")) and f"{native['timeline']['frame_count']} frames" \
            in reply.get("message", "") and not reply.get("warnings") and rec.get("stillPending") == 0
        checks[f"{name}_timeline_and_keys"] = timeline_ok(rec, native["timeline"]) and keys_ok(rec, None)
        checks[f"{name}_frames_match"] = len(rows) >= MIN_FRAMES and all(passes(r) for r in rows)
        report[name] = {"reply": reply, "summary": summary(rows), "keys": rec.get("keys"),
                        "rows": [r for r in rows if not passes(r)][:5]}
        print(f"{name}: " + json.dumps(report[name]["summary"]) + " reply: " + reply.get("message", "none"))

    if "mailbox" in loads:
        mailbox_check("mailbox_without_plugin", loads["mailbox"], os.path.join(run, "ds-mailbox"), "mailbox")
    else:
        checks["mailbox_without_plugin_loaded"] = False
    if plugin_run:
        pjob = load(os.path.join(plugin_run, "job.json"))
        presult = load(os.path.join(plugin_run, "result.json"))
        checks["plugin_run_without_errors"] = presult["ok"] and not presult["errors"] and "plugin" in presult["loads"]
        if "plugin" in presult["loads"]:
            pdata = load(pjob["combos"][0])
            first = (pdata, skeletons_of(pdata))
            mailbox_check("mailbox_with_plugin", presult["loads"]["plugin"], os.path.join(plugin_run, "ds-plugin"),
                          "plugin")
        report["plugin_errors"] = presult["errors"]

    failed = [k for k, v in checks.items() if not v]
    ok = not failed
    with open(os.path.join(run, "anim-check.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "checks": checks, "failed": failed, "report": report}, f, indent=1)
    print(json.dumps(checks, indent=1))
    print("all passed" if ok else f"FAILED: {failed}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
