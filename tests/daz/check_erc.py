# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 6: check the ERC rules of src/dbb_format/formula.py against Daz Studio.

Reads a tests/daz/probe_erc.dsa run (work/daz-runs/<run>: erc_graph.json, samples.json), evaluates every property of
Genesis 9 the graph reaches from the raw values alone (bone channels and controls as set in each sample) and compares
with the value Daz computed. Properties of fitted figures are left out (they follow the figure's properties by name).
Also compares every spline with Daz's own evaluation of it (getKeyOpValue at 121 points per link).

Known Daz anomaly, reported apart: Daz Studio 6.26 reads twice the formula's value for some Genesis 9 Flex morphs that
have an alias on a bone (and for the alias), which ones depending on what the script did before
(docs/ai/agents/platform-facts.md). Only exact doubling of body_bs_Flex* morphs and their aliases is set aside; any
other difference fails.

With --negative it also checks that two wrong rules (chord slopes at the spline ends; multiplying before adding) fail.

Run: python -I tests/daz/check_erc.py work/daz-runs/<run> [--negative]   (exit 0 = all within tolerance)
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "src"))
from dbb_format import formula  # noqa: E402

OPS = {0: "add", 3: "multiply", 5: "add", 6: "spline"}
INTERP = {0: "linear", 1: "constant", 2: "tcb"}
FIGURE = "Genesis9/"


def controls_from_probe(nodes):
    """Control records (format/SPEC.md "Controls") for every figure property; unsupported links raise."""
    out = {}
    for nid, r in nodes.items():
        if not nid.startswith(FIGURE):
            continue
        inputs = []
        for link in r["links"]:
            f = link["fields"]
            if f["type"] not in OPS:
                raise ValueError(f"{nid}: unsupported ERC type {f['type']}")
            if not link["from"].startswith(FIGURE):
                raise ValueError(f"{nid}: input from another figure {link['from']}")
            inp = {"op": OPS[f["type"]], "source": {"control": link["from"]}, "scalar": f["scalar"],
                   "addend": f["addend"]}
            if inp["op"] == "spline":
                inp["keys"] = [[k[0], k[1]] for k in link["keys"]]
                inp["interpolation"] = INTERP[f["keyInterpolation"]]
            inputs.append(inp)
        out[nid] = {"value": r["raw"] if r["raw"] is not None else 0.0, "min": r["min"], "max": r["max"],
                    "clamped": bool(r["clamped"]), "inputs": inputs}
    return out


FLEX = re.compile(r"^Genesis9/[^:]+:body_bs_Flex\w+$|^Genesis9/body_bs_Flex\w+:Value$")
TOL = 1e-5  # Daz evaluates in single precision; relative to max(1, |value|)


def compare(controls, samples, nodes=None):
    """(worst, where, checked, doubled): worst relative error outside the known anomaly, and the Flex properties Daz
    read at exactly twice the formula (when `nodes` is given; else every difference counts)."""
    index = {k: i for i, k in enumerate(samples["ids"])}
    worst, where, checked = 0.0, None, 0
    doubled = {}
    aliased = set()
    if nodes is not None:
        aliased = {k for k, n in nodes.items() if n.get("alias")} | {n["alias_target"] for n in nodes.values()
                                                                    if n.get("alias_target")}
    for pose in samples["poses"]:
        settings = dict(pose["settings"])
        for cid, c in controls.items():
            if cid in settings:
                c["value"] = settings[cid]
        values = formula.evaluate(controls, lambda s: 0.0)
        for cid, v in values.items():
            d = pose["values"][index[cid]] if cid in index else None
            if d is None:
                continue
            err = abs(v - d) / max(1.0, abs(d))
            checked += 1
            twice = None
            if nodes is not None and cid in aliased:
                twice = min(max(2.0 * v, nodes[cid]["min"]), nodes[cid]["max"])
            if err > TOL and twice is not None and FLEX.match(cid) and abs(d - twice) <= TOL * max(1.0, abs(d)):
                doubled[cid] = doubled.get(cid, 0) + 1
                continue
            if err > worst:
                worst, where = err, (cid, pose["label"], v, d)
    return worst, where, checked, doubled


def compare_splines(nodes):
    """Worst difference between formula.spline and Daz's getKeyOpValue samples of every keyed link."""
    worst, where, n = 0.0, None, 0
    for nid, r in nodes.items():
        for link in r["links"]:
            if not link.get("op_samples"):
                continue
            keys = [[k[0], k[1]] for k in link["keys"]]
            interp = INTERP[link["fields"]["keyInterpolation"]]
            for x, d in link["op_samples"]:
                if not isinstance(d, (int, float)):
                    raise ValueError(f"{nid}: Daz gave no value for getKeyOpValue({x})")
                err = abs(formula.spline(keys, interp, x) - d)
                n += 1
                if err > worst:
                    worst, where = err, (nid, x, d)
    return worst, where, n


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        return 2
    run = args[0]
    with open(os.path.join(run, "erc_graph.json"), encoding="utf-8") as f:
        nodes = json.load(f)["nodes"]
    with open(os.path.join(run, "samples.json"), encoding="utf-8") as f:
        samples = json.load(f)
    if not any("alias" in n for n in nodes.values()):
        print("this run has no alias or getKeyOpValue data: run the current tests/daz/probe_erc.dsa")
        return 1
    worst, where, checked, doubled = compare(controls_from_probe(nodes), samples, nodes)
    ok = worst <= TOL
    print(f"rules: {checked} values in {len(samples['poses'])} samples, worst relative error {worst:.3g} at {where}")
    print(f"known Daz anomaly (Flex morph read at twice the formula): {len(doubled)} properties, "
          f"{sum(doubled.values())} values: {sorted(doubled)}")
    sworst, swhere, sn = compare_splines(nodes)
    ok = ok and sworst <= 1e-9 and sn > 0
    print(f"splines: {sn} getKeyOpValue samples, worst difference {sworst:.3g} at {swhere}")
    if "--negative" in sys.argv:
        saved_segments, saved_combine = formula.segments, formula.combine

        def chord_segments(keys, interpolation):
            # wrong rule: chord slopes at the end keys instead of 0
            pieces = saved_segments(keys, "linear" if len(keys) == 2 and interpolation == "tcb" else interpolation)
            return pieces

        def multiply_first(control, contributions):
            total, factor = 0.0, 1.0
            for inp, c in zip(control["inputs"], contributions):
                if inp["op"] == "multiply":
                    factor *= c
                else:
                    total += c
            v = control["value"] * factor + total  # wrong rule: own value scaled, inputs added after
            return min(max(v, control["min"]), control["max"]) if control["clamped"] else v

        for name, patch in (("chord slopes", ("segments", chord_segments)), ("multiply first", ("combine", multiply_first))):
            setattr(formula, patch[0], patch[1])
            try:
                w, at, _, _ = compare(controls_from_probe(nodes), samples, nodes)
            finally:
                formula.segments, formula.combine = saved_segments, saved_combine
            fails = w > TOL
            print(f"negative control '{name}': worst {w:.3g} at {at} -> {'fails as it should' if fails else 'PASSES (bad)'}")
            ok = ok and fails
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
