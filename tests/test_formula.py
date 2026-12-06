"""Daz ERC formulas (src/dbb_format/formula.py): evaluation rules and the Blender expressions built from them.

Keys and graphs here are made up; the rules themselves were measured on Genesis 9 (tests/daz/check_erc.py).
"""

import math
import random
import re
import unittest

import _support  # noqa: F401
from dbb_format import formula as F


def run_expression(expr, variables):
    """Evaluate a simple expression the way Blender does (same syntax for what formula.py writes)."""
    allowed = re.fullmatch(r"[0-9a-zA-Z_.+\-*/(),<>=! ]*", expr)
    assert allowed, expr
    names = {"clamp": lambda v, lo, hi: min(max(v, lo), hi), "degrees": math.degrees}
    names.update(variables)
    return eval(expr, {"__builtins__": {}}, names)  # noqa: S307 - test helper on generated text


def control(value=0.0, inputs=(), lo=0.0, hi=1.0, clamped=True):
    return {"value": value, "min": lo, "max": hi, "clamped": clamped, "inputs": list(inputs)}


def bone(name, axis="x"):
    return {"bone": name, "channel": "rotation", "axis": axis}


class SplineTest(unittest.TestCase):
    def test_two_key_tcb_is_smoothstep(self):
        keys = [[0, 0], [90, 1]]
        for x in (0.0, 10.0, 22.5, 45.0, 80.0, 90.0):
            t = x / 90.0
            self.assertAlmostEqual(F.spline(keys, "tcb", x), 3 * t * t - 2 * t ** 3, places=12)

    def test_tcb_slope_at_inner_keys(self):
        keys = [[0, 0], [90, 0], [155, 1]]
        h = 1e-6
        slope = (F.spline(keys, "tcb", 90 + h) - F.spline(keys, "tcb", 90 - h)) / (2 * h)
        self.assertAlmostEqual(slope, 1.0 / 155.0, places=6)
        # zero slope at the ends, so the first piece dips below 0 before the inner key
        self.assertLess(F.spline(keys, "tcb", 45), 0.0)
        end = (F.spline(keys, "tcb", 155) - F.spline(keys, "tcb", 155 - h)) / h
        self.assertAlmostEqual(end, 0.0, places=4)

    def test_holds_end_values_outside_keys(self):
        keys = [[-135, 1], [-75, 0], [0.5, 0]]
        for interp in F.INTERPOLATIONS:
            self.assertEqual(F.spline(keys, interp, -200), 1.0)
            self.assertEqual(F.spline(keys, interp, 30), 0.0)

    def test_linear_and_constant(self):
        keys = [[0, 0], [10, 1], [20, 3]]
        self.assertAlmostEqual(F.spline(keys, "linear", 15), 2.0)
        self.assertAlmostEqual(F.spline(keys, "constant", 15), 1.0)
        self.assertAlmostEqual(F.spline(keys, "constant", 9.99), 0.0)

    def test_pieces_join(self):
        keys = [[-30, 0.2], [0, 1], [25, -0.5], [60, 0.75]]
        for interp in ("linear", "tcb"):
            for _, x1, _ in F.segments(keys, interp)[:-1]:
                self.assertAlmostEqual(F.spline(keys, interp, x1 - 1e-9), F.spline(keys, interp, x1 + 1e-9), places=6)

    def test_bad_keys(self):
        with self.assertRaises(F.FormulaError):
            F.segments([[0, 0], [0, 1]], "tcb")
        with self.assertRaises(F.FormulaError):
            F.segments([[0, 0], [1, 1]], "bezier")
        with self.assertRaises(F.FormulaError):
            F.segments([], "linear")


class EvaluateTest(unittest.TestCase):
    def graph(self):
        # a corrective: spline of a bone channel, times a switch; a second one reads the first (character variant)
        return {
            "switch": control(1.0),
            "jcm": control(0.0, [
                {"op": "spline", "source": bone("forearm", "y"), "keys": [[-135, 1], [-75, 0], [0.5, 0]],
                 "interpolation": "tcb", "scalar": 1.0, "addend": 0.0},
                {"op": "multiply", "source": {"control": "switch"}, "scalar": 1.0, "addend": 0.0},
            ]),
            "variant": control(0.0, [
                {"op": "add", "source": {"control": "jcm"}, "scalar": 1.0, "addend": 0.0},
                {"op": "multiply", "source": {"control": "character"}, "scalar": 1.0, "addend": 0.0},
            ]),
            "character": control(0.4),
            "twist": control(0.0, [
                {"op": "add", "source": bone("upperarm", "x"), "scalar": -0.75, "addend": 0.0},
            ], -180, 180),
            "linear": control(0.0, [
                {"op": "add", "source": bone("thigh", "z"), "scalar": 1 / 90, "addend": 0.0},
                {"op": "add", "source": {"control": "twist"}, "scalar": 0.0, "addend": 0.25},
            ]),
        }

    def test_values(self):
        g = self.graph()
        pose = {("forearm", "y"): -105.0, ("upperarm", "x"): 40.0, ("thigh", "z"): 99.0}
        v = F.evaluate(g, lambda s: pose[(s["bone"], s["axis"])])
        jcm = F.spline([[-135, 1], [-75, 0], [0.5, 0]], "tcb", -105.0)
        self.assertAlmostEqual(v["jcm"], jcm)
        self.assertAlmostEqual(v["variant"], 0.4 * jcm)
        self.assertAlmostEqual(v["twist"], -30.0)
        self.assertEqual(v["linear"], 1.0)  # 1.1 + 0.25 clamped

    def test_switch_off(self):
        g = self.graph()
        g["switch"]["value"] = 0.0
        v = F.evaluate(g, lambda s: -120.0)
        self.assertEqual(v["jcm"], 0.0)

    def test_unclamped_and_own_value(self):
        c = control(0.5, [{"op": "add", "source": bone("a"), "scalar": 2.0, "addend": 1.0}], clamped=False)
        self.assertEqual(F.evaluate({"c": c}, lambda s: 3.0)["c"], 7.5)

    def test_cycle_and_unknown(self):
        g = {"a": control(0, [{"op": "add", "source": {"control": "b"}, "scalar": 1, "addend": 0}]),
             "b": control(0, [{"op": "add", "source": {"control": "a"}, "scalar": 1, "addend": 0}])}
        with self.assertRaises(F.FormulaError):
            F.evaluate(g, lambda s: 0)
        with self.assertRaises(F.FormulaError):
            F.order(g)
        with self.assertRaises(F.FormulaError):
            F.evaluate({"a": control(0, [{"op": "add", "source": {"control": "zz"}, "scalar": 1, "addend": 0}])},
                       lambda s: 0)

    def test_order(self):
        ids = F.order(self.graph())
        self.assertLess(ids.index("switch"), ids.index("jcm"))
        self.assertLess(ids.index("jcm"), ids.index("variant"))
        self.assertLess(ids.index("twist"), ids.index("linear"))


class ExpressionTest(unittest.TestCase):
    def test_num(self):
        self.assertEqual(F.num(0), "0.0")
        self.assertEqual(F.num(-2.5), "(-2.5)")
        self.assertEqual(F.num(1.25e-7), "0.000000125")
        self.assertNotIn("e", F.num(1e20))
        self.assertEqual(float(F.num(0.1)), 0.1)

    def test_spline_expression_matches_with_any_scale(self):
        rng = random.Random(5)
        cases = [([[0, 0], [90, 1]], "tcb"), ([[0, 0], [90, 0], [155, 1]], "tcb"),
                 ([[-135, 1], [-75, 0], [0.5, 0]], "tcb"), ([[-30, 0.2], [0, 1], [25, -0.5], [60, 0.75]], "linear"),
                 ([[0, 0], [10, 1], [20, 3]], "constant"), ([[5, 0.3]], "tcb")]
        for keys, interp in cases:
            for scale in (1.0, -1.0, math.degrees(1.0), -math.degrees(1.0), 0.37):
                expr = F.spline_expression(keys, interp, "v", scale)
                for _ in range(200):
                    x = rng.uniform(-200, 200)
                    got = run_expression(expr, {"v": x / scale})
                    want = F.spline(keys, interp, x)
                    if interp == "constant" and any(abs(x - k[0]) < 1e-9 for k in keys):
                        continue
                    self.assertAlmostEqual(got, want, places=9, msg=(keys, interp, scale, x))

    def test_control_expression_matches_evaluate(self):
        g = EvaluateTest().graph()
        rng = random.Random(11)
        # bone channels read in radians with a sign, controls read directly
        scales = {("forearm", "y"): -math.degrees(1.0), ("upperarm", "x"): math.degrees(1.0),
                  ("thigh", "z"): -math.degrees(1.0)}

        def var_of(src):
            if "control" in src:
                return "c_" + src["control"], 1.0
            return f"b_{src['bone']}_{src['axis']}", scales[(src["bone"], src["axis"])]

        for _ in range(300):
            pose = {k: rng.uniform(-140, 120) for k in scales}
            values = F.evaluate(g, lambda s: pose[(s["bone"], s["axis"])])
            env = {f"b_{b}_{a}": pose[(b, a)] / scales[(b, a)] for b, a in scales}
            env.update({"c_" + k: v for k, v in values.items()})
            for cid, c in g.items():
                self.assertAlmostEqual(run_expression(F.control_expression(c, var_of), env), values[cid], places=9,
                                       msg=cid)

    def test_negative_control_wrong_sign_fails(self):
        # reading a negated channel without its sign must give other values
        keys = [[-135, 1], [-75, 0], [0.5, 0]]
        expr = F.spline_expression(keys, "tcb", "v", 1.0)
        self.assertGreater(abs(run_expression(expr, {"v": 105.0}) - F.spline(keys, "tcb", -105.0)), 0.1)

    def test_only_simple_expression_syntax(self):
        g = EvaluateTest().graph()
        for c in g.values():
            e = F.control_expression(c, lambda s: ("v", -57.29577951308232) if "bone" in s else ("w", 1.0))
            self.assertIsNone(re.search(r"\d[eE][+-]?\d", e), e)
            self.assertIsNone(re.search(r"[\[\]{}'\"]|\*\*|lambda|import", e), e)

    def test_atom(self):
        for s in ("a", "0.5", "(-0.5)", "clamp(a,0.0,1.0)", "((-0.5)+a)", "(1.0 if a<=0.0 else 2.0)"):
            self.assertEqual(F.atom(s), s)
        for s in ("(-0.5)+a", "a*b", "clamp(a,0.0,1.0)*2.0", "(a)+(b)", "0.5*(a)"):
            self.assertEqual(F.atom(s), f"({s})")


SCALES = {("forearm", "y"): -math.degrees(1.0), ("upperarm", "x"): math.degrees(1.0), ("thigh", "z"): -math.degrees(1.0)}
NAMES = {("forearm", "y"): "a", ("upperarm", "x"): "b", ("thigh", "z"): "c"}  # one letter, as the importer names them


def bone_var(src):
    key = (src["bone"], src["axis"])
    return NAMES[key], SCALES[key]


def bone_env(pose):
    return {NAMES[k]: pose[k] / SCALES[k] for k in SCALES}


class FoldTest(unittest.TestCase):
    """Constant controls folded away, the rest inlined into one expression per root."""

    ROOTS = ("jcm", "variant", "twist", "linear")

    def test_constants_fold(self):
        folded = F.fold(EvaluateTest().graph(), self.ROOTS)
        self.assertEqual(folded["switch"], 1.0)
        self.assertEqual(folded["character"], 0.4)
        self.assertEqual(folded["variant"]["factor"], 0.4)
        self.assertEqual([i["source"] for i in folded["variant"]["inputs"]], [{"control": "jcm"}])
        self.assertEqual(len(folded["jcm"]["inputs"]), 1)  # the switch became a factor of 1

    def test_zero_factor_is_a_constant(self):
        g = EvaluateTest().graph()
        g["switch"]["value"] = 0.0
        folded = F.fold(g, self.ROOTS)
        self.assertEqual(folded["jcm"], 0.0)
        self.assertEqual(folded["variant"], 0.0)  # reads only jcm: pruned too
        self.assertIsInstance(folded["twist"], dict)

    def test_expressions_match_evaluate(self):
        g = EvaluateTest().graph()
        folded = F.fold(g, self.ROOTS)
        rng = random.Random(3)
        for _ in range(300):
            pose = {k: rng.uniform(-150, 130) for k in SCALES}
            values = F.evaluate(g, lambda s: pose[(s["bone"], s["axis"])])
            env = bone_env(pose)
            for cid in self.ROOTS:
                e = F.driver_expression(folded, cid, bone_var)
                self.assertLessEqual(len(e), F.EXPRESSION_LIMIT)
                # long ones fall back to 8 significant digits: about 1e-7 here, against the 0.001 of plan item 6
                self.assertAlmostEqual(run_expression(e, env), values[cid], delta=1e-6, msg=(cid, e))

    def test_negative_control_changed_constant_fails(self):
        # the expressions carry the constants: folding with another character value must give other values
        g = EvaluateTest().graph()
        folded = F.fold(g, ["variant"])
        g["character"]["value"] = 1.0
        want = F.evaluate(g, lambda _: -110.0)["variant"]
        got = run_expression(F.driver_expression(folded, "variant", bone_var), {"a": -110.0 / SCALES[("forearm", "y")]})
        self.assertGreater(abs(got - want), 0.1)

    def test_spline_of_a_control_is_refused(self):
        g = EvaluateTest().graph()
        g["linear"]["inputs"].append({"op": "spline", "source": {"control": "twist"}, "keys": [[0, 0], [1, 1]],
                                      "interpolation": "linear"})
        with self.assertRaises(F.FormulaError):
            F.folded_expression(F.fold(g, ["linear"]), "linear", bone_var)

    def test_long_expressions_use_fewer_digits_or_fail(self):
        def adds(n):
            return {"c": control(0.0, [{"op": "add", "source": bone("upperarm", "x"), "scalar": 1 / 7 + k,
                                        "addend": 0.0} for k in range(n)], clamped=False)}

        folded = F.fold(adds(20), ["c"])
        self.assertGreater(len(F.folded_expression(folded, "c", bone_var)), F.EXPRESSION_LIMIT)
        e = F.driver_expression(folded, "c", bone_var)
        self.assertLessEqual(len(e), F.EXPRESSION_LIMIT)
        want = F.evaluate(adds(20), lambda _: math.degrees(0.5))["c"]
        self.assertAlmostEqual(run_expression(e, {"b": 0.5}), want, delta=1e-6 * abs(want))
        with self.assertRaises(F.FormulaError):
            F.driver_expression(F.fold(adds(40), ["c"]), "c", bone_var)


def add(cid, scalar=1.0, addend=0.0):
    return {"op": "add", "source": {"control": cid}, "scalar": scalar, "addend": addend}


def slider_graph():
    """Sliders (format/SPEC.md "Sliders"): a preset driving face controls, a face control read by a spline, a morph
    that also depends on the pose, a long sum of sliders, and a control that is constant (not exported as a slider)."""
    g = {
        "preset": control(0.0, lo=0.0, hi=1.0),
        "smile": control(0.0, [add("preset", 0.8)], -1.0, 1.0),
        "wide": control(0.0, [add("preset", -0.5, 0.1)], -1.0, 1.0, clamped=False),
        "dial": control(0.3),  # not a slider: folded into a constant
        "grin": control(0.0, [add("smile"), add("dial", 2.0)], 0.0, 1.0),
        "squint": control(0.0, [{"op": "spline", "source": {"control": "smile"}, "keys": [[0, 0], [0.5, 0.2], [1, 1]],
                                 "interpolation": "tcb"}]),
        "jcm": control(0.0, [{"op": "spline", "source": bone("forearm", "y"), "keys": [[-135, 1], [-75, 0], [0.5, 0]],
                              "interpolation": "tcb"},
                             {"op": "multiply", "source": {"control": "wide"}, "scalar": 1.0, "addend": 0.5}], 0, 2),
        "jaw": control(0.0, [add("smile", 12.5), add("wide", -7.25)], -180, 180, clamped=False),
        "pivot": control(10.0, [add("smile", 0.35), add("preset", -0.125)], -1000, 1000, clamped=False),
    }
    for k in range(9):  # long: a sum of every slider many times
        g[f"s{k}"] = control(0.0, [add("preset", 0.1 + k / 7), add("smile", 1 / 3 + k), add("wide", -k / 11)],
                             -50, 50, clamped=False)
    g["long"] = control(0.0, [add(f"s{k}", 1 / (k + 3)) for k in range(9)], -50, 50, clamped=False)
    return g


SLIDERS = ("preset", "smile", "wide")
TARGETS = ("grin", "squint", "jcm", "jaw", "pivot", "long", "smile")


def slider_key(src):
    if "slider" in src:
        return ("slider", src["slider"]), 1.0
    return ("bone", src["bone"], src["axis"]), SCALES[(src["bone"], src["axis"])]


def run_drivers(drivers, cut, targets, sliders, pose):
    """Values of the targets as Blender would compute them: cut controls first, each driver from its variables."""
    computed = {}

    def env(names):
        out = {}
        for var, key in names.items():
            if key[0] == "slider":
                out[var] = sliders[key[1]]
            elif key[0] == "control":
                out[var] = computed[key[1]]
            else:
                out[var] = pose[(key[1], key[2])] / SCALES[(key[1], key[2])]
        return out

    for cid in cut:
        expr, names = drivers[cid]
        computed[cid] = run_expression(expr, env(names))
    return {t: run_expression(drivers[t][0], env(drivers[t][1])) for t in targets}


class SliderTest(unittest.TestCase):
    def test_fold_keeps_sliders_live(self):
        folded = F.fold(slider_graph(), TARGETS, SLIDERS)
        self.assertEqual(folded["dial"], 0.3)
        self.assertTrue(folded["preset"]["own"])  # a slider without inputs is still a variable
        self.assertEqual(folded["preset"]["value"], 0.0)
        self.assertFalse(folded["grin"]["own"])
        self.assertAlmostEqual(folded["grin"]["value"], 0.6)  # the constant dial folded in
        # without sliders everything here but the pose-driven corrective is a constant
        plain = F.fold(slider_graph(), TARGETS)
        self.assertIsInstance(plain["grin"], float)
        self.assertIsInstance(plain["jcm"], dict)

    def test_evaluate_own_values(self):
        g = slider_graph()
        v = F.evaluate(g, lambda s: 0.0, {"preset": 0.5, "smile": 0.25})
        self.assertAlmostEqual(v["smile"], 0.25 + 0.4)
        self.assertAlmostEqual(v["grin"], 1.0)  # 0.65 + 0.6 clamped
        self.assertEqual(g["smile"]["value"], 0.0)  # the records are not changed

    def test_planned_drivers_match_evaluate(self):
        g = slider_graph()
        folded = F.fold(g, TARGETS, SLIDERS)
        drivers, cut = F.plan_drivers(folded, TARGETS, slider_key)
        self.assertIn("smile", cut)  # read by a spline
        self.assertTrue(cut)
        for cid, (expr, _) in drivers.items():
            self.assertLessEqual(len(expr), F.EXPRESSION_LIMIT, cid)
        for c in cut:  # each after the cut controls it reads
            reads = [k[1] for k in drivers[c][1].values() if k[0] == "control"]
            self.assertTrue(all(cut.index(r) < cut.index(c) for r in reads), c)
        rng = random.Random(9)
        for _ in range(300):
            own = {"preset": rng.uniform(0, 1), "smile": rng.uniform(-1, 1), "wide": rng.uniform(-1.5, 1.5)}
            pose = {k: rng.uniform(-150, 130) for k in SCALES}
            want = F.evaluate(g, lambda s: pose[(s["bone"], s["axis"])], own)
            got = run_drivers(drivers, cut, TARGETS, own, pose)
            for t in TARGETS:
                # long ones fall back to 8 or 7 significant digits before anything is cut (as in FoldTest)
                self.assertAlmostEqual(got[t], want[t], delta=1e-5 * max(1.0, abs(want[t])), msg=t)

    def test_negative_control_wrong_slider_value_fails(self):
        g = slider_graph()
        drivers, cut = F.plan_drivers(F.fold(g, TARGETS, SLIDERS), TARGETS, slider_key)
        pose = {k: 0.0 for k in SCALES}
        want = F.evaluate(g, lambda s: 0.0, {"preset": 0.5, "smile": 0.2, "wide": 0.0})
        got = run_drivers(drivers, cut, TARGETS, {"preset": 0.5, "smile": 0.0, "wide": 0.0}, pose)
        self.assertGreater(abs(got["jaw"] - want["jaw"]), 1.0)

    def test_nothing_cut_when_it_fits(self):
        folded = F.fold(EvaluateTest().graph(), FoldTest.ROOTS)
        drivers, cut = F.plan_drivers(folded, FoldTest.ROOTS, slider_key)
        self.assertEqual(cut, [])
        for cid in FoldTest.ROOTS:  # the same expressions as before sliders, variables named in order of appearance
            names = {}

            def var_of(src):
                key, scale = slider_key(src)
                return names.setdefault(key, F.variable_name(len(names))), scale

            self.assertEqual(drivers[cid][0], F.driver_expression(folded, cid, var_of))

    def test_many_sliders_shared_out_to_partial_sums(self):
        # a control reading 60 sliders (Genesis 9's lip centres read some 25): too long even with every control cut
        names = [f"x{k}" for k in range(60)]
        g = {n: control(0.0, lo=-1, hi=1) for n in names}
        g["y"] = control(0.25, [add(n, 1 / 7 + k) for k, n in enumerate(names)], -500, 500)
        g["z"] = control(0.0, [add("y", 0.5), {"op": "multiply", "source": {"control": "x0"}, "scalar": 2.0,
                                               "addend": 1.0}], -500, 500, clamped=False)
        folded = F.fold(g, ["y", "z"], names)
        drivers, cut = F.plan_drivers(folded, ["y", "z"], slider_key)
        self.assertTrue(any(c.startswith("y#") for c in cut), cut)
        self.assertNotIn("y#1", folded)  # the caller's nodes are left as they were
        for cid, (expr, _) in drivers.items():
            self.assertLessEqual(len(expr), F.EXPRESSION_LIMIT, cid)
        for c in cut:  # each after the cut controls it reads
            reads = [k[1] for k in drivers[c][1].values() if k[0] == "control"]
            self.assertTrue(all(cut.index(r) < cut.index(c) for r in reads), c)
        rng = random.Random(12)
        for _ in range(200):
            own = {n: rng.uniform(-1, 1) for n in names}
            want = F.evaluate(g, lambda s: 0.0, own)
            got = run_drivers(drivers, cut, ["y", "z"], own, {})
            for t in ("y", "z"):  # clamp of y kept on y itself, after the partial sums
                self.assertAlmostEqual(got[t], want[t], delta=1e-5 * max(1.0, abs(want[t])), msg=t)
        # negative control: the same sliders with one partial sum left out are off
        part = next(c for c in cut if c.startswith("y#"))
        broken = dict(drivers, **{part: ("0.0", {})})
        own = {n: 0.01 for n in names}  # within y's range: about 18
        self.assertGreater(abs(run_drivers(broken, cut, ["y"], own, {})["y"] - F.evaluate(g, lambda s: 0.0, own)["y"]),
                           1.0)

    def test_single_input_too_long_fails(self):
        keys = [[k * 3.0 - 60.0, (k % 7) / 7.0 + k / 1000.0] for k in range(41)]
        g = {"y": control(0.0, [{"op": "spline", "source": bone("forearm", "y"), "keys": keys,
                                 "interpolation": "tcb"}], 0, 2)}
        with self.assertRaises(F.FormulaError):
            F.plan_drivers(F.fold(g, ["y"]), ["y"], slider_key)

    def test_sum_node(self):
        g = slider_graph()
        folded = F.fold(g, TARGETS, SLIDERS)
        folded["#loc"] = F.sum_node(folded, [(0.01, "jaw"), (-0.02, "pivot"), (5.0, "dial")], constant=0.1)
        folded["#const"] = F.sum_node(folded, [(2.0, "dial")], constant=1.0)
        self.assertEqual(folded["#const"], 1.6)
        drivers, cut = F.plan_drivers(folded, ["#loc", "#const"], slider_key)
        own = {"preset": 0.3, "smile": -0.4, "wide": 0.7}
        want = F.evaluate(g, lambda s: 0.0, own)
        got = run_drivers(drivers, cut, ["#loc", "#const"], own, {k: 0.0 for k in SCALES})
        self.assertAlmostEqual(got["#loc"], 0.1 + 0.01 * want["jaw"] - 0.02 * want["pivot"] + 1.5, places=9)
        self.assertEqual(got["#const"], 1.6)


if __name__ == "__main__":
    unittest.main()
