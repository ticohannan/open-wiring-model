# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""What a link's checks say once the unknowns are allowed to move.

For each check the formulas are evaluated with every parameter at its typical
value and at every combination of minimum and maximum of the parameters that
have a range. A check is

``ok``        when it passes at every combination,
``depends``   when it passes at the typical values and fails at some combination:
              the parameters listed under ``measure_first`` decide it,
``fails``     when it fails at the typical values.

``measure_first`` ranks the parameters that are not yet documented or measured by
how far each one alone moves the result across its range.
"""

from __future__ import annotations

import itertools

from .links import BIG, LinkModel

MAX_ENUMERATED = 12  # parameters taken through min and max together; the rest stay typical


def _swings(model: LinkModel, typ: dict, base: dict) -> dict[str, dict[str, float]]:
    """Per result name: how far each ranged parameter alone moves it."""
    out: dict[str, dict[str, float]] = {}
    for name, quantity in model.params.items():
        if not quantity.spread:
            continue
        lo = model.evaluate({**typ, name: quantity.min})
        hi = model.evaluate({**typ, name: quantity.max})
        for key in base:
            out.setdefault(key, {})[name] = abs(hi[key] - lo[key])
    return out


def analyse(model: LinkModel) -> dict:
    typ = model.typ()
    base = model.evaluate(typ)
    swings = _swings(model, typ, base)
    rows = []
    worst_values = {}
    for check in model.checks:
        if check.name not in base:
            rows.append({"check": check.name, "text": check.text, "kind": check.kind, "limit": check.limit,
                         "sense": check.sense, "unit": check.unit, "basis": check.basis, "status": "simulated only"})
            continue
        sw = swings.get(check.name, {})
        ranked = sorted((n for n in sw if sw[n] > 0), key=lambda n: -sw[n])
        chosen = ranked[:getattr(model, 'enumerate_limit', MAX_ENUMERATED)]
        worst, best, worst_at = base[check.name], base[check.name], {}
        for combo in itertools.product(("min", "max"), repeat=len(chosen)):
            v = dict(typ)
            for n, c in zip(chosen, combo):
                v[n] = model.params[n].at(c)
            val = model.evaluate(v)[check.name]
            if check.margin(val) < check.margin(worst):
                worst, worst_at = val, dict(zip(chosen, combo))
            if check.margin(val) > check.margin(best):
                best = val
        if check.passes(worst):
            status = "ok"
        elif check.passes(base[check.name]):
            status = "depends"
        else:
            status = "fails"
        first = [n for n in ranked if not model.params[n].known and model.params[n].label != "calculated"][:5]
        rows.append({"check": check.name, "text": check.text, "kind": check.kind, "limit": check.limit,
                     "sense": check.sense, "unit": check.unit, "basis": check.basis, "status": status,
                     "typ": base[check.name], "worst": worst, "best": best, "worst_at": worst_at,
                     "measure_first": first})
        worst_values[check.name] = {**typ, **{n: model.params[n].at(c) for n, c in worst_at.items()}}
    return {"link": model.id, "type": model.type, "label": model.label, "typ": base, "checks": rows,
            "worst_values": worst_values}


def worst_case(model: LinkModel, result: dict) -> tuple[str, dict]:
    """The check with the least margin among real checks, and the parameter values that give it."""
    real = [r for r in result["checks"] if r["kind"] == "check" and "worst" in r]
    if not real:
        return "", model.typ()
    by = {c.name: c for c in model.checks}
    row = min(real, key=lambda r: by[r["check"]].margin(r["worst"]) / (abs(r["limit"]) or 1.0))
    return row["check"], result["worst_values"][row["check"]]


def number(x: float, unit: str) -> str:
    from .quantity import fmt
    if abs(x) >= BIG:
        return "never"
    if unit == "bit":
        return f"{x:.3g} bit"
    return fmt(x, unit)
