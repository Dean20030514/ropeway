# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz ERC formulas: evaluation, and the same formulas as Blender driver expressions (format/SPEC.md "Controls").

Measured in Daz Studio 6.26 on Genesis 9 (`tests/daz/probe_erc.dsa`, `tests/daz/check_erc.py`): a property's value is

    clamp((own value + sum of additive inputs) * product of multiplicative inputs, min, max)    (clamp if clamped)

where an additive input is `scalar * source + addend` (Daz DeltaAdd and Add) or a spline of the source (Keyed), and a
multiplicative input is `scalar * source + addend` (Multiply). A "tcb" spline (tension, continuity and bias 0, the only
kind Genesis 9 uses) is cubic Hermite per segment with slope 0 at the first and the last key and slope
`(y[i+1] - y[i-1]) / (x[i+1] - x[i-1])` at the keys between; a "linear" spline joins the keys with lines; outside its
keys a spline holds the end values.

The expressions use only what Blender evaluates without Python ("simple expressions": arithmetic, comparisons, the
conditional operator, clamp, degrees), so drivers run with script auto-execution off.
"""

OPS = ("add", "multiply", "spline")
INTERPOLATIONS = ("linear", "tcb", "constant")


class FormulaError(ValueError):
    pass


# ------------------------------------------------------------------ splines

def segments(keys, interpolation):
    """Polynomial pieces of a spline: [(x0, x1, (c0, c1, c2, c3))], value c0 + c1 u + c2 u^2 + c3 u^3, u = x - x0."""
    if interpolation not in INTERPOLATIONS:
        raise FormulaError(f"unknown interpolation {interpolation!r}")
    if not keys:
        raise FormulaError("a spline needs at least one key")
    xs = [float(k[0]) for k in keys]
    ys = [float(k[1]) for k in keys]
    if any(b <= a for a, b in zip(xs, xs[1:])):
        raise FormulaError("spline keys must have increasing x")
    n = len(keys)
    out = []
    m = [0.0] * n
    if interpolation == "tcb":
        for i in range(1, n - 1):
            m[i] = (ys[i + 1] - ys[i - 1]) / (xs[i + 1] - xs[i - 1])
    for i in range(n - 1):
        h = xs[i + 1] - xs[i]
        dy = ys[i + 1] - ys[i]
        if interpolation == "constant":
            c = (ys[i], 0.0, 0.0, 0.0)
        elif interpolation == "linear":
            c = (ys[i], dy / h, 0.0, 0.0)
        else:
            c = (ys[i], m[i], (3.0 * dy / h - 2.0 * m[i] - m[i + 1]) / h, (m[i] + m[i + 1] - 2.0 * dy / h) / (h * h))
        out.append((xs[i], xs[i + 1], c))
    return out


def spline(keys, interpolation, x):
    pieces = segments(keys, interpolation)
    if x <= float(keys[0][0]):
        return float(keys[0][1])
    if x >= float(keys[-1][0]):
        return float(keys[-1][1])
    for x0, x1, (c0, c1, c2, c3) in pieces:
        if x <= x1:
            u = x - x0
            return c0 + u * (c1 + u * (c2 + u * c3))
    return float(keys[-1][1])


# ------------------------------------------------------------------ evaluation

def input_value(inp, x):
    """What one input contributes when its source has the value x."""
    op = inp["op"]
    if op == "spline":
        return spline(inp["keys"], inp["interpolation"], x)
    if op in ("add", "multiply"):
        return inp["scalar"] * x + inp["addend"]
    raise FormulaError(f"unknown op {op!r}")


def combine(control, contributions):
    """A control's value from its inputs' contributions (same order as control["inputs"])."""
    total = control["value"]
    factor = 1.0
    for inp, c in zip(control["inputs"], contributions):
        if inp["op"] == "multiply":
            factor *= c
        else:
            total += c
    v = total * factor
    if control["clamped"]:
        v = min(max(v, control["min"]), control["max"])
    return v


def evaluate(controls, read_source, own=None, roots=None):
    """Values of every control, or with `roots` (control ids) of those and the controls they read. `controls` maps id
    to Control records; `read_source(source)` gives the value of a source that is not a control (a bone channel);
    `own` maps control ids to own values that replace their `value` (sliders set to other values). Raises FormulaError
    on cycles and unknown controls."""
    values = {}
    active = set()
    own = own or {}

    def value_of(cid):
        if cid in values:
            return values[cid]
        if cid not in controls:
            raise FormulaError(f"unknown control {cid!r}")
        if cid in active:
            raise FormulaError(f"cycle through control {cid!r}")
        active.add(cid)
        c = controls[cid]
        contributions = []
        for inp in c["inputs"]:
            src = inp["source"]
            x = value_of(src["control"]) if "control" in src else read_source(src)
            contributions.append(input_value(inp, x))
        active.discard(cid)
        values[cid] = combine(dict(c, value=own[cid]) if cid in own else c, contributions)
        return values[cid]

    for cid in controls if roots is None else roots:
        value_of(cid)
    return values


def order(controls):
    """Control ids with every control after the controls it reads (raises FormulaError on cycles)."""
    done, active, out = set(), set(), []

    def visit(cid):
        if cid in done:
            return
        if cid in active:
            raise FormulaError(f"cycle through control {cid!r}")
        active.add(cid)
        for inp in controls[cid]["inputs"]:
            src = inp["source"]
            if "control" in src:
                if src["control"] not in controls:
                    raise FormulaError(f"unknown control {src['control']!r}")
                visit(src["control"])
        active.discard(cid)
        done.add(cid)
        out.append(cid)

    for cid in controls:
        visit(cid)
    return out


# ------------------------------------------------------------------ folding

def fold(controls, roots, sliders=()):
    """Fold what depends neither on the pose nor on a slider. Returns {id: node} for the roots and every control they
    read, where a node is a float (a constant: the control reads no bone and no slider, or a constant factor of 0
    cancels what it reads) or a dict {"value", "own", "factor", "clamped", "min", "max", "inputs"}: own value (0 for a
    slider) plus constant additive inputs, whether the slider's own value is added as a variable (`own`, see
    format/SPEC.md "Sliders"), product of the constant multiplicative inputs, and the inputs that are still live
    (sources: bones or non-constant controls). Its value is
    clamp((own variable + value + live additive inputs) * factor * live multiplicative inputs).
    `sliders`: ids of the slider controls."""
    sliders = frozenset(sliders)
    memo, active = {}, set()

    def node(cid):
        if cid in memo:
            return memo[cid]
        if cid not in controls:
            raise FormulaError(f"unknown control {cid!r}")
        if cid in active:
            raise FormulaError(f"cycle through control {cid!r}")
        active.add(cid)
        c = controls[cid]
        own = cid in sliders
        base, factor, live = 0.0 if own else float(c["value"]), 1.0, []
        for inp in c["inputs"]:
            src = inp["source"]
            if "control" in src:
                sub = node(src["control"])
                if isinstance(sub, float):
                    v = input_value(inp, sub)
                    if inp["op"] == "multiply":
                        factor *= v
                    else:
                        base += v
                    continue
            live.append(inp)
        active.discard(cid)
        if factor == 0.0 or not (live or own):
            v = 0.0 if factor == 0.0 else base * factor
            if c["clamped"]:
                v = min(max(v, float(c["min"])), float(c["max"]))
            memo[cid] = float(v)
        else:
            memo[cid] = {"value": base, "own": own, "factor": factor, "clamped": bool(c["clamped"]),
                         "min": float(c["min"]), "max": float(c["max"]), "inputs": live}
        return memo[cid]

    for cid in roots:
        node(cid)
    return memo


# ------------------------------------------------------------------ Blender expressions

DIGITS = 10  # significant digits written into expressions (Blender stores at most 255 characters)
EXPRESSION_LIMIT = 255


def num(x, digits=None):
    """A number for a simple expression: no exponent notation, negative numbers in parentheses. With `digits`,
    rounded to that many significant digits."""
    x = float(x)
    if x == 0.0:
        return "0.0"
    if digits:
        x = float(f"{x:.{digits}g}")
    s = repr(x)
    if "e" in s or "E" in s:
        s = format(x, ".20f").rstrip("0")
        if s.endswith("."):
            s += "0"
    return f"({s})" if x < 0 else s


def spline_expression(keys, interpolation, var, scale=1.0, digits=None):
    """The spline of a source whose Daz value is `scale * var`, as an expression in `var` (exact: the knots and
    slopes are rescaled, the pieces stay the same cubics; `digits` rounds the numbers written)."""
    if scale == 0.0:
        raise FormulaError("scale must not be 0")
    pieces = segments(keys, interpolation)
    first, last = float(keys[0][1]), float(keys[-1][1])

    def num(x):
        return globals()["num"](x, digits)

    if not pieces:
        return num(first)
    # var = x / scale and u = x - x0 = scale * (var - x0 / scale), so c_k u^k = c_k scale^k (var - x0 / scale)^k
    conv = [(x0 / scale, x1 / scale, (c0, c1 * scale, c2 * scale * scale, c3 * scale ** 3))
            for x0, x1, (c0, c1, c2, c3) in pieces]
    if scale > 0:
        ordered = [(base, hi, c) for base, hi, c in conv]  # by increasing var
        low_value, high_value, start = first, last, conv[0][0]
    else:
        ordered = [(base, base, c) for base, _, c in reversed(conv)]  # a piece's upper var bound is x0 / scale
        low_value, high_value, start = last, first, conv[-1][1]
    expr = num(high_value)
    for base, hi, c in reversed(ordered):
        if abs(base) <= EXPAND_LIMIT:
            piece = _horner(_expand(c, base, abs(hi - base)), var, num)
        else:
            u = f"({var}-{num(base)})"
            piece = _horner(c, u, num)
        expr = f"({piece} if {var}<={num(hi)} else {expr})"
    return f"({num(low_value)} if {var}<={num(start)} else {expr})"


EXPAND_LIMIT = 4.0  # expand pieces into powers of the variable only near 0 (radians), where no precision is lost


def _expand(c, b, width):
    """Coefficients of c0 + c1 u + c2 u^2 + c3 u^3, u = v - b, as a polynomial in v (v within `width` of b)."""
    c0, c1, c2, c3 = c
    p = (c0 - c1 * b + c2 * b * b - c3 * b ** 3, c1 - 2.0 * c2 * b + 3.0 * c3 * b * b, c2 - 3.0 * c3 * b, c3)
    reach = max(1.0, abs(b) + width)
    size = max(abs(x) * reach ** k for k, x in enumerate(c))
    # rounding left over from cancelled terms: a term that stays below 1e-12 of the largest over the piece
    return tuple(0.0 if abs(x) * reach ** k <= 1e-12 * size else x for k, x in enumerate(p))


def _horner(p, var, num):
    """p[0] + p[1] v + p[2] v^2 + p[3] v^3 in Horner form, zero coefficients left out."""
    d = max((k for k in range(len(p)) if p[k] != 0.0), default=0)
    expr = num(p[d])
    for k in range(d - 1, -1, -1):
        inner = f"{var}*{atom(expr)}"
        expr = inner if p[k] == 0.0 else f"{num(p[k])}+{inner}"
    return atom(expr)


def input_expression(inp, var, scale=1.0, digits=None):
    if inp["op"] == "spline":
        return spline_expression(inp["keys"], inp["interpolation"], var, scale, digits)
    if inp["op"] in ("add", "multiply", "divide"):  # "divide": product_node's, not a format op
        k = inp["scalar"] * scale
        term = var if k == 1.0 else f"{num(k, digits)}*{var}"
        return term if inp["addend"] == 0 else f"({term}+{num(inp['addend'], digits)})"
    raise FormulaError(f"unknown op {inp['op']!r}")


def atom(s):
    """`s` as an operand: unchanged when it is a name, a number or wholly enclosed in one pair of parentheses (a
    function call included), else parenthesized."""
    if s.replace("_", "a").replace(".", "0").isalnum():
        return s
    start = s.find("(")
    if start < 0 or not s.endswith(")") or not s[:start].replace("_", "a").isalnum() and start != 0:
        return f"({s})"
    depth = 0
    for i, ch in enumerate(s[start:], start):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0 and i != len(s) - 1:
                return f"({s})"
    return s


def folded_expression(folded, cid, var_of, digits=DIGITS, cut=frozenset()):
    """The value of `cid` (a node of `fold`) as one simple expression, the controls it reads inlined except those in
    `cut`. `var_of(source)` gives (variable name, scale) with the source's Daz value = scale * variable, for a bone
    source, `{"slider": id}` (a slider's own value) and `{"control": id}` (a control in `cut`, computed elsewhere).
    A spline must read a bone, a constant or a cut control (its variable appears in every piece); FormulaError
    otherwise."""
    n = folded[cid]
    if isinstance(n, float):
        return num(n, digits)
    adds, mults, divs = [], [], []
    if n.get("own"):
        var, scale = var_of({"slider": cid})
        adds.append(var if scale == 1.0 else f"{num(scale, digits)}*{var}")
    for inp in n["inputs"]:
        src = inp["source"]
        if "control" in src and src["control"] in cut:
            var, scale = var_of({"control": src["control"]})
        elif "control" in src:
            if inp["op"] == "spline":
                raise FormulaError(f"{cid}: a spline of control {src['control']!r} cannot be inlined")
            var, scale = atom(folded_expression(folded, src["control"], var_of, digits, cut)), 1.0
        else:
            var, scale = var_of(src)
        e = input_expression(inp, var, scale, digits)
        if inp["op"] == "divide":
            divs.append(e)
        else:
            (mults if inp["op"] == "multiply" else adds).append(e)
    parts = ([num(n["value"], digits)] if n["value"] != 0 else []) + adds
    expr = "+".join(parts) if parts else "0.0"
    factors = ([num(n["factor"], digits)] if n["factor"] != 1.0 else []) + mults
    if factors and expr == "1.0":  # a product (product_node)
        expr = "*".join(atom(f) for f in factors)
    elif factors:
        expr = "*".join([atom(expr)] + [atom(f) for f in factors])
    if divs:
        expr = atom(expr) + "".join(f"/{atom(d)}" for d in divs)
    if n["clamped"]:
        expr = f"clamp({expr},{num(n['min'], digits)},{num(n['max'], digits)})"
    return expr


def sum_node(folded, terms, constant=0.0):
    """A node like those of `fold` for `constant + sum of scalar * control` over `terms` [(scalar, control id)]: what
    an importer drives from several controls (a Blender channel made of Daz channels, units converted). Constant
    controls are added to the constant; a float when nothing is live."""
    inputs = []
    for scalar, cid in terms:
        n = folded[cid]
        if isinstance(n, float):
            constant += scalar * n
        elif scalar != 0.0:
            inputs.append({"op": "add", "source": {"control": cid}, "scalar": float(scalar), "addend": 0.0})
    if not inputs:
        return float(constant)
    return {"value": float(constant), "own": False, "factor": 1.0, "clamped": False, "min": 0.0, "max": 0.0,
            "inputs": inputs}


def product_node(folded, factors, divisors=()):
    """A node like those of `fold` for the product of the controls `factors` divided by the controls `divisors` (ids):
    what an importer scales a bone by (format/SPEC.md "Sliders", scale channels). Constant controls are folded into a
    constant factor; a float when nothing is live. Its inputs use the op "divide", which only such nodes have."""
    k, inputs = 1.0, []
    for op, ids in (("multiply", factors), ("divide", divisors)):
        for cid in ids:
            n = folded[cid]
            if isinstance(n, float):
                if op == "divide" and n == 0.0:
                    raise FormulaError(f"control {cid!r} is 0 and divides")
                k = k * n if op == "multiply" else k / n
            else:
                inputs.append({"op": op, "source": {"control": cid}, "scalar": 1.0, "addend": 0.0})
    if not inputs:
        return float(k)
    return {"value": 1.0, "own": False, "factor": float(k), "clamped": False, "min": 0.0, "max": 0.0,
            "inputs": inputs}


def node_value(node, values):
    """The value of a node of `fold` (or `sum_node`, `product_node`) for control values `values` (id -> value) and
    bone sources read as 0: what a driver made from it gives. Splines of bones are not supported (ValueError)."""
    if isinstance(node, float):
        return node
    total = node["value"]
    factor = node["factor"]
    if node["own"]:
        raise ValueError("a slider's own node: read its value from `values`")
    for inp in node["inputs"]:
        src = inp["source"]
        if "control" not in src:
            raise ValueError("node_value reads controls only")
        x = input_value(inp, values[src["control"]]) if inp["op"] != "divide" else \
            inp["scalar"] * values[src["control"]] + inp["addend"]
        if inp["op"] == "multiply":
            factor *= x
        elif inp["op"] == "divide":
            factor /= x
        else:
            total += x
    v = total * factor
    if node["clamped"]:
        v = min(max(v, node["min"]), node["max"])
    return v


def variable_name(i):
    letters = "abcdefghijklmnopqrstuvwxyz"
    return letters[i] if i < len(letters) else f"v{i}"


def _named(folded, cid, keyof, digits, cut):
    """(expression, {variable: key}) for `cid`, its variables named a, b, ... in the order they appear."""
    names = {}

    def var_of(src):
        if "control" in src:
            key, scale = ("control", src["control"]), 1.0
        else:
            key, scale = keyof(src)
        if key not in names:
            names[key] = variable_name(len(names))
        return names[key], scale

    expr = folded_expression(folded, cid, var_of, digits, cut)
    return expr, {v: k for k, v in names.items()}


def _split(folded, cid, parts=2):
    """Share the added inputs of node `cid` out to `parts` new nodes "<cid>#1", "<cid>#2", ... (partial sums) and
    make `cid` read those instead; its own value, constant, factor, multiply inputs and clamp stay. Returns the new
    ids, [] when there is nothing to share out. Changes `folded` (plan_drivers passes its own copy)."""
    n = folded[cid]
    adds = [inp for inp in n["inputs"] if inp["op"] not in ("multiply", "divide")]
    if len(adds) < 2:
        return []
    base = cid if isinstance(cid, str) else "/".join(str(x) for x in cid)
    size = -(-len(adds) // parts)
    ids, inputs = [], [inp for inp in n["inputs"] if inp["op"] in ("multiply", "divide")]
    for k in range(0, len(adds), size):
        pid = f"{base}#{k // size + 1}"
        folded[pid] = {"value": 0.0, "own": False, "factor": 1.0, "clamped": False, "min": 0.0, "max": 0.0,
                       "inputs": adds[k:k + size]}
        ids.append(pid)
        inputs.append({"op": "add", "source": {"control": pid}, "scalar": 1.0, "addend": 0.0})
    folded[cid] = dict(n, inputs=inputs)
    return ids


def plan_drivers(folded, targets, keyof, limit=EXPRESSION_LIMIT):
    """Simple expressions for Blender drivers of `targets` (ids of nodes in `folded`, controls or `sum_node`s added to
    it), each at most `limit` characters. The controls a target reads are inlined, with 10, 8 or 7 significant
    digits; when even 7 are too long, or a spline reads a control, that control is "cut": computed by a driver of its
    own and read as a variable (the longest one first, until the expression fits). A node that is still too long
    with every control it reads cut (Genesis 9's lip centres read some 25 sliders) gets its added inputs shared out to
    partial sums "<id>#1", "<id>#2", ..., cut controls like the others (`_split`, again as long as needed).

    `keyof(source)` gives (key, scale) for a bone source or `{"slider": id}`: the variable stands for the hashable
    `key`, and the source's Daz value = scale * variable. Returns (drivers, cut): `drivers` maps every target and
    every cut control to (expression, {variable: key}), the key of a cut control being ("control", id); `cut` lists
    the cut controls, each after the cut controls it reads. Raises FormulaError when an expression cannot be made
    short enough (a single input longer than `limit`, such as a spline with many keys)."""
    folded = dict(folded)  # partial sums are added to this copy only
    order, seen, done, cut = [], set(), {}, set()

    def kids_of(cid):
        out = []
        for inp in folded[cid]["inputs"]:
            sub = inp["source"].get("control")
            if sub is not None and not isinstance(folded[sub], float) and sub not in out:
                out.append(sub)
        return out

    def solve(cid):
        if cid in seen:
            return
        seen.add(cid)
        if isinstance(folded[cid], float):
            return
        for sub in kids_of(cid):
            solve(sub)
        for inp in folded[cid]["inputs"]:
            sub = inp["source"].get("control")
            if inp["op"] == "spline" and sub is not None and not isinstance(folded[sub], float):
                cut.add(sub)
        while True:
            for digits in (DIGITS, 8, 7):
                expr, names = _named(folded, cid, keyof, digits, cut)
                if len(expr) <= limit:
                    break
            else:
                # cutting a control that inlines as one variable gains nothing
                rest = [k for k in kids_of(cid) if k not in cut and len(done[k][0]) > 3]
                if rest:
                    cut.add(max(rest, key=lambda k: len(done[k][0])))
                    continue
                parts = _split(folded, cid)
                if not parts:
                    raise FormulaError(f"{cid}: expression of {len(expr)} characters is longer than {limit}")
                for p in parts:
                    solve(p)
                    cut.add(p)
                continue
            break
        done[cid] = (expr, names)
        order.append(cid)

    for t in targets:
        solve(t)
    drivers = {t: (num(folded[t]), {}) if isinstance(folded[t], float) else done[t] for t in targets}
    order_ = [c for c in order if c in cut]
    for c in order_:
        drivers[c] = done[c]
    return drivers, order_
