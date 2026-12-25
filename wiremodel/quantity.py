# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""A number with its range, its unit and where it comes from.

Every electrical value in a wiring model is a quantity::

    {"typ": 100, "min": 85, "max": 115, "unit": "ohm",
     "label": "documented", "source": "TIA-568 category 5e", "date": "2026-12-24"}

``label`` is one of ``documented`` (a data sheet or standard says so), ``assumed``
(a guess to be replaced), ``calculated`` (derived from other quantities),
``simulated`` or ``measured`` (with ``source`` naming who, when and the instrument).
A quantity is *known* when it is documented or measured. An unknown is an assumed
quantity with a wide range; ``typ`` may be left out, and the middle of the range
is then used (the geometric middle when the range spans more than a decade).
"""

from __future__ import annotations

import math

LABELS = ("documented", "assumed", "calculated", "simulated", "measured")
KNOWN = ("documented", "measured")
MARK = {"documented": "", "measured": " (measured)", "calculated": " (calc.)",
        "simulated": " (sim.)", "assumed": " ?"}

_PREFIX = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")]
_UNIT = {"ohm": "Ω", "F": "F", "H": "H", "V": "V", "A": "A", "s": "s", "m": "m", "Hz": "Hz",
         "ohm/m": "Ω/m", "F/m": "F/m", "s/m": "s/m", "": ""}


class QuantityError(ValueError):
    pass


class Q:
    """One quantity. Build with :func:`q`."""

    __slots__ = ("typ", "min", "max", "unit", "label", "source", "date", "note")

    def __init__(self, typ=None, min=None, max=None, unit="", label="assumed", source="", date="", note=""):
        if label not in LABELS:
            raise QuantityError(f"label {label!r} is not one of {LABELS}")
        lo = min if min is not None else typ
        hi = max if max is not None else typ
        if lo is None or hi is None:
            raise QuantityError("a quantity needs 'typ', or both 'min' and 'max'")
        if lo > hi:
            raise QuantityError(f"min {lo} is above max {hi}")
        if typ is None:
            typ = math.sqrt(lo * hi) if lo > 0 and hi / lo > 10 else (lo + hi) / 2
        if not lo <= typ <= hi:
            raise QuantityError(f"typ {typ} is outside {lo} to {hi}")
        self.typ, self.min, self.max = float(typ), float(lo), float(hi)
        self.unit, self.label, self.source, self.date, self.note = unit, label, source, date, note

    @property
    def known(self) -> bool:
        return self.label in KNOWN

    @property
    def spread(self) -> bool:
        return self.max > self.min

    def at(self, corner: str = "typ") -> float:
        return {"typ": self.typ, "min": self.min, "max": self.max}[corner]

    def as_dict(self) -> dict:
        d = {"typ": self.typ, "unit": self.unit, "label": self.label}
        if self.spread:
            d["min"], d["max"] = self.min, self.max
        for k in ("source", "date", "note"):
            if getattr(self, k):
                d[k] = getattr(self, k)
        return d

    def text(self, with_range: bool = False) -> str:
        s = fmt(self.typ, self.unit)
        if with_range and self.spread:
            s += f" ({fmt(self.min, self.unit)} to {fmt(self.max, self.unit)})"
        return s + MARK[self.label]

    def __repr__(self) -> str:
        return f"Q({self.text(True)})"


def q(value, unit: str = "", where: str = "") -> Q:
    """Make a :class:`Q` from a dict. A bare number is refused: it has no label."""
    if isinstance(value, Q):
        return value
    if isinstance(value, dict):
        known = {k: value[k] for k in ("typ", "min", "max", "label", "source", "date", "note") if k in value}
        if "label" not in known:
            raise QuantityError(f"{where or 'quantity'}: no 'label' (one of {', '.join(LABELS)})")
        try:
            return Q(unit=value.get("unit", unit), **known)
        except QuantityError as e:
            raise QuantityError(f"{where or 'quantity'}: {e}") from None
    raise QuantityError(f"{where or 'quantity'}: {value!r} is a bare value; write it as "
                        '{"typ": ..., "unit": ..., "label": ...}')


def fmt(x: float, unit: str = "") -> str:
    """Engineering notation: 4.7 kΩ, 52 pF, 8.7 µs."""
    u = _UNIT.get(unit, unit)
    if x == 0 or unit in ("m", ""):
        return f"{x:.3g} {u}".strip()
    ax = abs(x)
    for scale, p in _PREFIX:
        if ax >= scale * 0.9995:
            return f"{x / scale:.3g} {p}{u}"
    return f"{x:.3g} {u}"
