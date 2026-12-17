# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5b acceptance, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item5b.py <run folder>

Daz Studio runs tests/daz/item5a_scene.dsa, which answers cmd-<n>.json files with what Daz Studio reads itself. This
check starts the repository's MCP server on the run's mailbox (<run>/dbmcp-mailbox) and, with the run's job.json (its
handoff: the three packages tests/blender/accept_item5b.py sent from Blender, their temporary content directory, which
no Daz maps, and the Daz package they started from):
  mode "main" (DBB_SCRIPTS = DazBlenderBridge's Daz scripts):
    with no figure in the scene a package loads nothing and the scene stays as it was; bad paths and packages (a
        daz_to_blender package, another format version, another format, a folder without a manifest) are refused;
    Genesis 9 from the user's content library (read only); a package whose clothing is missing after its map loaded
        fails and the scene is put back;
    the figure package: the morph with Blender's value, every channel its pose preset sets; one undo puts every value
        back (the morph stays at 0);
    the bake package: the map on its material's Displacement Strength with its range; one undo puts it back;
    the clothing package: fitted to Genesis 9 by the Transfer Utility and saved into the content directory, the
        presence busy and fresh while it loads; one undo leaves it (DazBlenderBridge fits it outside the undo
        history); loading it again is refused until replace; it has Daz's own clothing's smoothing and content type;
    plan item 31's two clothing packages (smoothing off; the item's own face group, a content type and 4 smoothing
        iterations): the fitted items have what they were sent with, and the result reads it back.
  mode "missing" (DBB_SCRIPTS = a folder without them): load_from_blender says DazBlenderBridge is not installed and
    changes nothing (the main run, where it is there, is the negative control).
Writes check.json into the run folder and prints one line per check. Exit code 0 = every check passed.
Rules: protocol/SPEC.md D12 (named in each check), with S9.
"""

import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_item5a as base  # noqa: E402
from check_item5a import Stop, fingerprint_diff  # noqa: E402

UNDO = "DazBlenderMCP load_from_blender"
# what DazBlenderBridge 0.4.0 gives clothing by default: Daz's own clothing's mesh smoothing (plan item 31)
SMOOTHING = {"type": "base_shape_matching", "iterations": 2, "collide": True, "collision_iterations": 3}
PROPS = {("rotation", "x"): "XRotate", ("rotation", "y"): "YRotate", ("rotation", "z"): "ZRotate",
         ("translation", "x"): "XTranslate", ("translation", "y"): "YTranslate", ("translation", "z"): "ZTranslate",
         ("scale", "x"): "XScale", ("scale", "y"): "YScale", ("scale", "z"): "ZScale", ("scale", "general"): "Scale"}


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def same_path(a, b):
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


def pose_values(duf_path, shown=None):
    """fingerprint key -> the value Daz Studio shows for every channel a pose preset sets
    (name://@selection[/<bone>]:?<channel>/<axis>/value for the figure's own node and its bones; slider morphs as
    ~<modifier>/<modifier>). Since exchange format 0.12 the preset holds own values, and the pose asset's `shown`
    (DazBlenderBridge SPEC rule 28) gives what Daz shows where formulas add to them: that value wins."""
    shown = shown or {}
    out = {}
    for a in read_json(duf_path)["scene"]["animations"]:
        url = a["url"]
        value = shown[url][0] if url in shown else a["keys"][0][1]
        target, _, channel = url.partition(":?")
        part = target[len("name://@selection"):]
        if part.startswith("#"):
            out[("morph", part[1:])] = value
            continue
        bone = part.lstrip("/") or None
        bits = channel.split("/")
        prop = PROPS.get((bits[0], bits[1])) if len(bits) >= 3 else None
        if prop:
            out[(bone, prop)] = value
    return out


def lookup(values, root, key):
    """The fingerprint value for (bone or None, property) or ("morph", modifier)."""
    who, prop = key
    if who == "morph":  # on the figure's own node (fitted items may get an auto-follow copy of the same name)
        found = [v for k, v in values.items() if k.startswith(f"{root}~{prop}/")]
    elif who is None:
        found = [values.get(f"{root}/{prop}")]
    else:  # the figure's own bone: fitted items' skeletons repeat its bones one level deeper (<root>/<item>/hip/...)
        keys = sorted((k for k in values if "~" not in k and k.startswith(f"{root}/") and k.endswith(f"/{who}/{prop}")),
                      key=len)
        found = [values[k] for k in keys if len(k) == len(keys[0])]
    return found[0] if len(found) == 1 else None


class Check(base.Check):
    def __init__(self, run):
        super().__init__(run)
        self.handoff = self.job.get("handoff") or {}
        self.pk = self.handoff.get("packages", {})
        self.expect = self.handoff.get("expect", {})
        self.g9 = None

    def manifest_of(self, kind):
        return read_json(self.pk[kind])

    def load_refused(self, args, *words, code="invalid_arguments"):
        r, _, text, _ = self.tool("load_from_blender", args)
        return r["isError"] and code in text and all(w in text for w in words), text[:400]

    def load_package(self, manifest, **args):
        """(result data or None, text, seconds, presence updates seen while it ran)."""
        stop, seen = threading.Event(), []

        def watch():
            last = None
            while not stop.is_set():
                p = self.presence()
                if p and p.get("updated") != last:
                    last = p.get("updated")
                    seen.append((round(time.monotonic(), 2), last, p.get("busy")))
                time.sleep(0.05)
        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        _, d, text, seconds = self.tool("load_from_blender", dict(args, manifest=manifest), timeout=120)
        stop.set()
        watcher.join()
        return d, text, seconds, seen

    def copy(self, name, manifest):
        folder = os.path.join(self.run, name)
        os.makedirs(folder)
        with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        return os.path.join(folder, "manifest.json").replace("\\", "/")

    # ------------------------------------------------------------ steps

    def start(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 120)
        self.must("presence lists the tools of plan item 5b, load_from_blender among them (rule D1)",
                  p and p["tools"] == base.APP_TOOLS and "load_from_blender" in p["tools"], p and p["tools"])
        self.client = base.Client(self.root, open(os.path.join(self.run, "server-stderr.txt"), "ab"))
        self.must("the handoff names the packages Blender sent (plan item 31's two clothing options too), each there",
                  sorted(self.pk) == ["bake", "clothing", "clothing_groups", "clothing_plain", "figure"]
                  and all(os.path.isfile(p) for p in self.pk.values()), self.handoff)

    def empty_scene(self):
        before = self.daz("state")
        figure = self.manifest_of("figure")
        os.makedirs(os.path.join(self.run, "no-manifest"))
        cases = [({"manifest": "pkg/manifest.json"}, ["absolute path"]),
                 ({"manifest": self.run.replace("\\", "/") + "/../pkg/manifest.json"}, ["'..'"]),
                 ({"manifest": self.run.replace("\\", "/") + "/nope/manifest.json"}, ["does not exist"]),
                 ({"manifest": os.path.join(self.run, "job.json").replace("\\", "/")}, ["is not a manifest.json"]),
                 ({"manifest": os.path.join(self.run, "no-manifest").replace("\\", "/")}, ["no manifest.json"]),
                 ({"manifest": self.handoff["daz_package"]}, ["written for Blender"]),
                 ({"manifest": self.copy("bad-version", dict(figure, format_version="9.9"))}, ["9.9"]),
                 ({"manifest": self.copy("bad-format", dict(figure, format="something"))},
                  ["not a DazBlenderBridge exchange package"])]
        wrong = [{"args": a, "got": t} for a, w in cases for ok, t in [self.load_refused(a, *w)] if not ok]
        self.check("bad paths and packages are refused before anything changes: relative, '..', missing, another "
                   "file, a folder without a manifest, a daz_to_blender package, another format version or format "
                   "(rule D12)", not wrong, wrong[:3])
        d, text, _, _ = self.load_package(self.pk["figure"])
        after = self.daz("state")
        self.check("with no figure in the scene the package loads nothing, the call fails saying so and the scene is "
                   "as it was (rule D12)",
                   d is None and "failed" in text and "could not load the package" in text
                   and "The scene was put back" in text and after["node_count"] == before["node_count"] == 0
                   and after["undo_caption"] == before["undo_caption"], {"text": text[:400], "after": after})

    def load_figure(self):
        _, d, text, _ = self.tool("load_content", {"path": base.FIGURE})
        added = (d or {}).get("added") or []
        self.must("load_content: Genesis 9", [a["path"] for a in added] == ["Genesis9"], d or text)
        self.g9 = added[0]["id"]
        self.daz("select", ids=[self.g9])
        self.root_path = next(r["path"] for r in self.daz("state")["roots"] if r["id"] == self.g9)

    def planted(self):
        """The bake package plus clothing whose file is missing: the map loads, then the clothing fails."""
        bake = self.manifest_of("bake")
        disp = next(a for a in bake["assets"] if a["type"] == "displacement")
        broken = dict(disp, type="clothing", name="McMissing", path=self.run.replace("\\", "/") + "/missing.duf",
                      value=None, projection="figure", saved_path=None)
        for k in ("material", "displacement_min", "displacement_max", "detail_level"):
            broken.pop(k, None)
        manifest = self.copy("planted", dict(bake, assets=bake["assets"] + [broken]))
        m0, fp0, s0 = self.daz("materials", id=self.g9), self.daz("fingerprint"), self.daz("state")
        d, text, _, _ = self.load_package(manifest)
        m1, fp1, s1 = self.daz("materials", id=self.g9), self.daz("fingerprint"), self.daz("state")
        fd = fingerprint_diff(fp0["values"], fp1["values"])
        self.record["planted"] = {"text": text[:600], "materials_changed": [k for k in m0 if m0[k] != m1.get(k)],
                                  "fingerprint": {k: v[:10] if isinstance(v, list) else list(v)[:10]
                                                  for k, v in fd.items()}}
        self.check("a load that fails part-way (its map loaded, then its clothing file is missing) is failed with the "
                   "loader's reason and the scene is put back: the map, the material values, every node and "
                   "property (rule D12)",
                   d is None and "McMissing" in text and "The scene was put back" in text and m1 == m0
                   and not fd["changed"] and not fd["removed"] and not fd["added"]
                   and s1["undo_caption"] == s0["undo_caption"], self.record["planted"])

    def figure_package(self):
        manifest = self.manifest_of("figure")
        pose_asset = next(a for a in manifest["assets"] if a["type"] == "pose")
        fp0, s0 = self.daz("fingerprint"), self.daz("state")
        d, text, seconds, _ = self.load_package(self.pk["figure"])
        fp1, s1 = self.daz("fingerprint"), self.daz("state")
        self.record["figure"] = {"result": d or text, "seconds": seconds}
        self.must("load_from_blender loads the figure package (rule D12)", d, text[:600])
        assert d is not None
        morph = (d["morphs"] or [{}])[0]
        dirs = d["content_directories"]
        self.check("the result lists the morph with Blender's value, the pose, the content directory as not mapped "
                   "(with the loader's warning) and the undo step (rule D12)",
                   len(d["morphs"]) == 1 and morph.get("name") == self.expect["morph"]
                   and abs(morph.get("value", 0) - self.expect["value"]) < 1e-4 and morph.get("mapped") is False
                   and morph.get("updated") is False and len(d["poses"]) == 1 and d["poses"][0]["channels"] > 0
                   and len(dirs) == 1 and same_path(dirs[0]["path"], self.handoff["content_dir"])
                   and dirs[0]["mapped"] is False and d["undo"] == UNDO
                   and any("is not a Daz content directory" in w for w in d["warnings"]),
                   {k: d[k] for k in ("morphs", "poses", "content_directories", "warnings", "undo")})
        values = fp1["values"]
        dialled = lookup(values, self.root_path, ("morph", self.expect["morph"]))
        want = pose_values(pose_asset["path"], pose_asset.get("shown"))
        off = {f"{k[0]}/{k[1]}": [v, lookup(values, self.root_path, k)] for k, v in want.items()
               if lookup(values, self.root_path, k) is None or abs(lookup(values, self.root_path, k) - v) > 0.01}
        self.record["figure"]["pose"] = {"channels": len(want), "off": dict(list(off.items())[:20])}
        self.check("Daz Studio shows the morph at Blender's value and every channel the pose preset sets (rule D12)",
                   dialled is not None and abs(dialled - self.expect["value"]) < 1e-4 and len(want) > 100 and not off,
                   {"morph": dialled, "channels": len(want), "off": dict(list(off.items())[:8])})
        self.check("the load is one undo step named DazBlenderMCP load_from_blender (rule D12)",
                   s1["undo_caption"] == UNDO and s0["undo_caption"] != UNDO, [s0["undo_caption"], s1["undo_caption"]])
        n1 = self.daz("nodes")
        u = self.daz("undo")
        fp2, n2 = self.daz("fingerprint"), self.daz("nodes")
        fd = fingerprint_diff(fp0["values"], fp2["values"])
        left = {k: fp2["values"][k] for k in fd["added"]}
        self.record["figure"]["undo"] = {"undo": u, "changed": fd["changed"][:20], "removed": fd["removed"][:20],
                                         "left": dict(list(left.items())[:20]),
                                         "nodes": [len(n1), len(n2)]}
        self.check("one undo puts every bone and property back as it was before the load (rule D12)",
                   u["undone"] == UNDO and not fd["changed"] and not fd["removed"]
                   and all(v == 0 for v in left.values()), self.record["figure"]["undo"])
        own = f"{self.root_path}~{self.expect['morph']}/Value"
        others = [k for k in left if k != own and not (k.startswith(f"{self.root_path}/") and "~" in k
                                                       and k.endswith("/Value"))]
        self.check("what that undo leaves is the loaded morph on the figure and auto-follow morphs on fitted items, "
                   "each at 0, nothing else (rule D12; human decision 2026-12-06)",
                   own in left and not others and all(v == 0 for v in left.values()), {"left": left, "others": others})

    def bake_package(self):
        manifest = self.manifest_of("bake")
        maps = [a for a in manifest["assets"] if a["type"] == "displacement"]
        m0 = self.daz("materials", id=self.g9)
        d, text, seconds, _ = self.load_package(self.pk["bake"])
        m1 = self.daz("materials", id=self.g9)
        self.record["bake"] = {"result": d or text, "seconds": seconds}
        self.must("load_from_blender loads the bake package (rule D12)", d, text[:600])
        assert d is not None
        wrong = []
        for a in maps:
            row = m1.get(a["material"], {})
            if not (same_path(row.get("map"), a["path"]) and abs(row.get("Minimum Displacement", 1e9)
                    - a["displacement_min"]) < 1e-6 and abs(row.get("Maximum Displacement", 1e9)
                    - a["displacement_max"]) < 1e-6 and row.get("Displacement Strength") == 1):
                wrong.append([a["material"], row])
        others = [k for k in m0 if k not in {a["material"] for a in maps} and m1.get(k) != m0[k]]
        self.check("each map is on its material's Displacement Strength with its range, and no other material "
                   "changed (rule D12)", maps and len(d["maps"]) == len(maps) and not wrong and not others,
                   {"maps": d["maps"], "wrong": wrong, "others": others})
        u = self.daz("undo")
        m2 = self.daz("materials", id=self.g9)
        self.record["bake"]["undo"] = {"undo": u, "changed": [k for k in m0 if m0[k] != m2.get(k)]}
        self.check("one undo takes the maps and the values off again (rule D12)", u["undone"] == UNDO and m2 == m0,
                   self.record["bake"]["undo"])

    def clothing_package(self):
        manifest = self.manifest_of("clothing")
        asset = manifest["assets"][0]
        f0, s0, n0 = self.daz("followers", id=self.g9), self.daz("state"), self.daz("nodes")
        d, text, seconds, seen = self.load_package(self.pk["clothing"])
        f1, s1, n1 = self.daz("followers", id=self.g9), self.daz("state"), self.daz("nodes")
        self.record["clothing"] = {"result": d or text, "seconds": seconds, "presence": seen[:80]}
        self.must("load_from_blender loads the clothing package (rule D12)", d, text[:600])
        assert d is not None
        new = [f for f in f1 if f["id"] not in {g["id"] for g in f0}]
        row = (d["clothing"] or [{}])[0]
        data = os.path.join(self.handoff["content_dir"], "data", "DazBlenderBridge", "Clothing", asset["name"])
        self.check("the clothing is fitted to Genesis 9 (the Transfer Utility) and saved as a wearable asset into the "
                   "content directory (rule D12)",
                   len(new) == 1 and new[0]["name"] == self.expect["clothing"] and len(d["clothing"]) == 1
                   and row.get("figure") == "Genesis 9" and same_path(row.get("saved"), asset["saved_path"])
                   and os.path.isfile(asset["saved_path"]) and os.path.isdir(data),
                   {"new": new, "clothing": d["clothing"], "warnings": d["warnings"][:5]})
        self.check("the clothing has Daz's own clothing's smoothing and content type, as the loader reads them back "
                   "(rule D12, plan item 31)",
                   row.get("smoothing") == self.smoothing(SMOOTHING) and row.get("content_type") == "Follower/Wardrobe"
                   and len(new) == 1 and len(new[0]["face_groups"]) > 1,
                   {"row": row, "face_groups": new[0]["face_groups"][:8] if new else None})
        busy = [b for _, _, b in seen]
        self.check("the presence stays fresh and shows busy while it loads, within the client's minute (rules M6, "
                   "D12; not due for a load under 5 s)", (True in busy or seconds < 5.5) and seconds < 55
                   and self.wait_until(lambda: (q := self.presence()) and q["busy"] is False, 10),
                   {"seconds": seconds, "updates": len(seen), "busy_seen": True in busy})
        u = self.daz("undo")
        f2, s2, n2 = self.daz("followers", id=self.g9), self.daz("state"), self.daz("nodes")
        ids0, ids1, ids2 = ({n["id"] for n in ns} for ns in (n0, n1, n2))
        rec = self.record["clothing"]["undo"] = {
            "undo": u, "followers": f2, "node_count": [s0["node_count"], s1["node_count"], s2["node_count"]],
            "loaded": [n for n in n1 if n["id"] not in ids0],  # in the scene right after the load
            "left": [n for n in n2 if n["id"] not in ids0],  # after the undo, not there before the load
            "back": [n for n in n2 if n["id"] not in ids0 | ids1],  # ... nor right after it (an undone delete)
            "gone": [n for n in n0 if n["id"] not in ids2]}
        self.check("one undo takes the load's step off the undo list (rule D12)",
                   u["undone"] == UNDO and u["redo_caption"] == UNDO and u["undo_caption"] == s0["undo_caption"],
                   u)
        self.check("and leaves the fitted clothing as it was, nothing else: DazBlenderBridge fits clothing outside the "
                   "undo history, so no unfitted mesh comes back (rule D12; human decision 2026-12-06)",
                   f2 == f1 and s2["node_count"] == s1["node_count"] and ids2 == ids1 and not rec["back"]
                   and [(n["path"], n["cls"]) for n in rec["loaded"]]
                   == [(f"{self.root_path}/{asset['name']}", "DzFigure")], rec)
        s3 = self.daz("state")
        ok, text = self.load_refused({"manifest": self.pk["clothing"]}, "already exist", "replace: true")
        s4 = self.daz("state")
        self.check("loading it again is refused while its saved asset exists, and nothing changes (rule D12)",
                   ok and s4["node_count"] == s3["node_count"] and s4["undo_caption"] == s3["undo_caption"], text)
        d2, text2, _, _ = self.load_package(self.pk["clothing"], replace=True)
        self.record["clothing"]["replace"] = d2 or text2
        self.check("with replace: true it loads and overwrites the saved asset, listing what it replaced (rule D12)",
                   d2 and d2["replaced"] and len(d2["clothing"]) == 1 and os.path.isfile(asset["saved_path"]),
                   d2 and {k: d2[k] for k in ("replaced", "clothing")} or text2)

    @staticmethod
    def smoothing(s):
        """What DazBlenderBridge's loader reads back from a fitted item with the Smoothing record `s` (None: none)."""
        return s and {"enabled": True, "type": s["type"], "iterations": s["iterations"],
                      "collision_item": "Genesis 9" if s["collide"] else None,
                      "collision_iterations": s["collision_iterations"], "interactive_update": False}

    def clothing_options(self):
        """Plan item 31: the packages sent with smoothing off, and with the item's own face group, a content type and
        4 smoothing iterations: Daz Studio's fitted items have them, and load_from_blender says so."""
        for name, expected in self.expect["options"].items():
            f0 = self.daz("followers", id=self.g9)
            d, text, seconds, _ = self.load_package(self.pk[name])
            f1 = self.daz("followers", id=self.g9)
            self.record[name] = {"result": d or text, "seconds": seconds}
            new = [f for f in f1 if f["id"] not in {g["id"] for g in f0}]
            row = (d["clothing"] or [{}])[0] if d else {}
            groups = new[0]["face_groups"] if len(new) == 1 else None
            own = groups == [self.expect["clothing"]]
            self.check(f"{name}: loaded and fitted with the smoothing ({json.dumps(expected['smoothing'])}), content "
                       f"type ({expected['content_type']}) and face groups ({expected['face_groups']}) it was sent "
                       "with (rule D12, plan item 31)",
                       d is not None and len(d["clothing"]) == 1 and row.get("saved") is None
                       and row.get("smoothing") == self.smoothing(expected["smoothing"])
                       and row.get("content_type") == expected["content_type"]
                       and groups is not None and own == (expected["face_groups"] == "blender")
                       and (own or len(groups) > 1),
                       {"row": row, "face_groups": groups and groups[:8], "text": None if d else text[:400]})

    def missing(self):
        before = self.daz("state")
        r, _, text, _ = self.tool("load_from_blender", {"manifest": self.pk["figure"]})
        after = self.daz("state")
        self.check("without DazBlenderBridge's Daz scripts load_from_blender says it is not installed and changes "
                   "nothing (rule D12; the main run, with them, is the negative control)",
                   r["isError"] and "failed" in text and "DazBlenderBridge is not installed" in text
                   and after == before, text[:400])

    def main(self):
        try:
            self.start()
            if self.job.get("mode") == "missing":
                self.missing()
            else:
                self.empty_scene()
                self.load_figure()
                for step in (self.planted, self.figure_package, self.bake_package, self.clothing_package,
                             self.clothing_options):
                    try:
                        step()
                    except Stop as e:  # one load that failed does not stop the others
                        self.check(f"{step.__name__}: later checks of this step skipped", False, str(e))
            p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 30)
            self.check("Daz Studio is not left busy", p, p)
            self.check("mailbox left clean (rule M7)", not self.leftovers(), self.leftovers())
        except Stop as e:
            self.check("later checks skipped", False, str(e))
        except Exception as e:  # a crash of the check is a failed check, with its record kept
            self.check("check ran", False, f"{type(e).__name__}: {e}; presence then: {self.presence()}")
        finally:
            if self.client:
                self.client.close()
            with open(os.path.join(self.run, "stop.json"), "w", encoding="ascii") as f:
                f.write("{}")
            # the driver closes Daz when this check ends: first let the scene script clear the scene (result.json)
            self.wait_until(lambda: os.path.exists(os.path.join(self.run, "result.json")), 60)
        ok = bool(self.results) and all(r["ok"] for r in self.results)
        with open(os.path.join(self.run, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "checks": self.results, "record": self.record}, f, ensure_ascii=False, indent=1)
        return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(sys.argv[1]).main())
