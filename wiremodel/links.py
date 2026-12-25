# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""Link models: an RS485 line, a pulse sent to several inputs, a supply feed.

Each model is built from a link's entry in a system file and the library. It holds

``params``    every quantity the link depends on, by name
``evaluate``  hand formulas: named results from one set of parameter values
``checks``    limits on those results
``deck``      an ngspice deck for one set of parameter values
``columns``, ``spans``  what the drawing shows

The formulas and the deck describe the same circuit, so a simulated result can be
set beside the calculated one. Limits that are a choice and not a standard are
marked assumed in the check's text.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .library import Library
from .quantity import Q, fmt, q

BIG = 1e9  # stands for "never" in a time result


class ModelError(ValueError):
    pass


@dataclass
class Check:
    name: str
    sense: str          # ">=" or "<="
    limit: float
    unit: str
    text: str
    kind: str = "check"  # "check" or "info"
    basis: str = ""      # where the limit comes from

    def passes(self, value: float) -> bool:
        return value >= self.limit if self.sense == ">=" else value <= self.limit

    def margin(self, value: float) -> float:
        return value - self.limit if self.sense == ">=" else self.limit - value


@dataclass
class LinkModel:
    id: str
    type: str
    label: str
    params: dict[str, Q] = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)
    columns: list[dict] = field(default_factory=list)   # {"title", "lines": [(text, label)]}
    spans: list[dict] = field(default_factory=list)     # {"lines": [(text, label)]} between columns i and i+1
    layout: str = "line"                                # "line" (stations along a cable) or "star"
    notes: list[str] = field(default_factory=list)
    traces: list[str] = field(default_factory=list)     # names of the voltages a deck writes, in order

    def marks(self, v: dict[str, float]) -> list[tuple[str, float]]:
        """Levels worth a line on a plot of the deck's voltages: (label, volts)."""
        return []

    def window(self, v: dict[str, float]) -> tuple[float, float] | None:
        """The stretch of the simulation worth plotting, in seconds; ``None`` for all of it."""
        return None

    def typ(self) -> dict[str, float]:
        return {k: v.typ for k, v in self.params.items()}

    def evaluate(self, v: dict[str, float]) -> dict[str, float]:  # pragma: no cover - set by the builder
        raise NotImplementedError

    def deck(self, v: dict[str, float], title: str = "") -> str:  # pragma: no cover
        raise NotImplementedError

    def simulated(self, meas: dict[str, float], v: dict[str, float]) -> dict[str, float]:  # pragma: no cover
        raise NotImplementedError


def _add(params: dict, name: str, quantity: Q) -> str:
    params.setdefault(name, quantity)
    return name


def _line(name: str, quantity: Q) -> tuple[str, str]:
    return (f"{name} {quantity.text(True)}", quantity.label)


def _num(x: float) -> str:
    return f"{x:.6g}"


def _header(title: str, model: LinkModel, v: dict[str, float]) -> list[str]:
    out = [f"* {title or model.label}", f"* link '{model.id}' ({model.type}); written by wiremodel, do not edit",
           "* parameter values used:"]
    for k in sorted(v):
        out.append(f"*   {k} = {_num(v[k])} {model.params[k].unit} [{model.params[k].label}]")
    return out


def _ladder(name: str, a: str, b: str, z0: float, td: float, r: float, t_edge: float, most: int = 24) -> list[str]:
    """A cable of impedance ``z0``, delay ``td`` and loop resistance ``r`` as a ladder from node a to node b.

    Sections are no longer than a third of the edge time, so the ladder carries the edge as the
    cable would; an RS485 bit is thousands of times longer than the cable, and a ladder keeps
    the simulation's time step from being set by the cable's delay.
    """
    n = max(1, min(most, math.ceil(td / max(t_edge / 3, 1e-12))))
    out, prev = [], a
    for k in range(n):
        mid, nxt = f"{name}_r{k}", (b if k == n - 1 else f"{name}_n{k}")
        out += [f"R{name}_{k} {prev} {mid} {_num(max(r / n, 1e-4))}",
                f"L{name}_{k} {mid} {nxt} {_num(z0 * td / n)}",
                f"C{name}_{k} {nxt} 0 {_num(td / z0 / n)}"]
        prev = nxt
    return out



# ---------------------------------------------------------------------------
# RS485
# ---------------------------------------------------------------------------

RELEASE_LIMIT = 0.35     # assumed: share of a bit by which a released line must read 1 again
ROUNDTRIP_LIMIT = 0.1    # assumed: echoes over within a tenth of a bit need no termination


def rs485(link_id: str, link: dict, lib: Library, labels: dict[str, str] | None = None) -> LinkModel:
    """Half-duplex RS485 line, stations in cable order.

    The circuit is the differential one: every node voltage is A minus B. A station
    is its receiver's resistance and capacitance, its termination when switched on,
    and bias resistors to its supply; it sits on a stub off the main cable. The
    first station that is powered sends one 0 bit and lets go.
    """
    labels = labels or {}
    m = LinkModel(link_id, "rs485", link.get("label", link_id))
    P = m.params
    stations = link.get("stations", [])
    if len(stations) < 2:
        raise ModelError(f"link '{link_id}': an RS485 line needs at least two stations")
    segs = link.get("segments_m", [])
    if len(segs) != len(stations) - 1:
        raise ModelError(f"link '{link_id}': {len(stations)} stations need {len(stations) - 1} entries in "
                         f"'segments_m' (cable length between neighbours, in cable order), found {len(segs)}")
    cable_id = link.get("cable", "cat5e_pair")
    cable = lib.cable(cable_id)
    for k in ("z0", "delay", "r"):
        _add(P, f"cable.{k}", cable[k])
    baud = float(link.get("baud", 115200))
    bit = 1.0 / baud

    S = []  # resolved stations
    for i, st in enumerate(stations):
        mod = st.get("module", "xy485")
        port = lib.port(mod, st.get("port", "bus"))
        sid = st.get("board", f"station{i}")
        s = {"id": sid, "mod": mod, "drive": port.get("drive", "both"), "powered": st.get("powered", True),
             "term": bool(st.get("termination")), "has_bias": "bias" in port, "stub": None, "ext": None,
             "failsafe": bool(port.get("failsafe"))}
        for k in ("vcc", "v_open", "r_out", "t_edge", "r_in", "c_in", "termination", "bias"):
            if k in port:
                _add(P, f"{mod}.{k}", port[k])
        s["thr"] = port["threshold"].typ
        if st.get("stub_m") is not None:
            s["stub"] = _add(P, f"stub.{sid}.length", q(st["stub_m"], "m", f"{link_id}.{sid}.stub_m"))
        if st.get("bias_ohm") is not None:
            s["ext"] = _add(P, f"bias.{sid}.ohm", q(st["bias_ohm"], "ohm", f"{link_id}.{sid}.bias_ohm"))
        S.append(s)
    for i, seg in enumerate(segs):
        _add(P, f"seg{i}.length", q(seg, "m", f"{link_id}.segments_m[{i}]"))
    thr = max(s["thr"] for s in S)
    powered = [s for s in S if s["powered"]]
    if not powered:
        raise ModelError(f"link '{link_id}': no station is powered")
    drv = powered[0]
    low_only = drv["drive"] == "low_only"

    def dc(v):
        g = i_b = 0.0
        for s in S:
            g += 1 / v[f"{s['mod']}.r_in"]
            if s["term"]:
                g += 1 / v[f"{s['mod']}.termination"]
            if s["powered"]:
                for key in ([f"{s['mod']}.bias"] if s["has_bias"] else []) + ([s["ext"]] if s["ext"] else []):
                    g += 1 / v[key]
                    i_b += v[f"{s['mod']}.vcc"] / v[key]
        return g, i_b

    def evaluate(v):
        g, i_b = dc(v)
        v_idle = i_b / g
        v0 = (i_b - v[f"{drv['mod']}.v_open"] / v[f"{drv['mod']}.r_out"]) / (g + 1 / v[f"{drv['mod']}.r_out"])
        length = sum(v[f"seg{i}.length"] for i in range(len(segs)))
        stubs = sum(v[s["stub"]] for s in S if s["stub"])
        c_total = (length + stubs) * v["cable.delay"] / v["cable.z0"] + sum(v[f"{s['mod']}.c_in"] for s in S)
        tau = c_total / g
        t_rel = tau * math.log((v_idle - v0) / (v_idle - thr)) if v_idle > thr else BIG
        td = length * v["cable.delay"]
        out = {"idle_v": v_idle, "low_v": -v0, "roundtrip_frac": 2 * td / bit,
               "tau_s": tau, "c_total_f": c_total, "delay_s": td}
        if low_only:
            out["release_frac"] = min(t_rel / bit, BIG)
        return out

    m.evaluate = evaluate
    failsafe = all(s["failsafe"] for s in S)
    m.checks = [
        Check("idle_v", ">=", thr, "V", "A minus B with every station silent", kind="info" if failsafe else "check",
              basis="TIA-485 receiver threshold; a 1 has to be read between frames"
                    + (". Every receiver here is described as fail-safe, so a level under the limit is still read as 1" if failsafe else "")),
        Check("low_v", ">=", thr, "V", "B minus A while a station sends a 0", basis="TIA-485 receiver threshold"),
    ]
    if low_only:
        m.checks.append(Check("release_frac", "<=", RELEASE_LIMIT, "bit",
                              "time for the line to read 1 again after a 0, as a share of one bit",
                              basis="assumed: a UART samples mid-bit; 0.35 leaves room for clock error"))
    m.checks.append(Check("roundtrip_frac", "<=", ROUNDTRIP_LIMIT, "bit",
                          "an echo's trip down the cable and back, as a share of one bit", kind="info",
                          basis="assumed: under a tenth of a bit, termination is not needed for signal quality"))

    def deck(v, title=""):
        t0, te = 2 * bit, v[f"{drv['mod']}.t_edge"]
        z0, dly = v["cable.z0"], v["cable.delay"]
        L = _header(title, m, v)
        L += ["* node voltages are A minus B (differential equivalent circuit)",
              "* the cable is a ladder of inductors and capacitors, in sections shorter than a third of the edge",
              f"* station '{drv['id']}' sends one 0 bit at {_num(t0)} s and lets go",
              f"Vctl ctl 0 PULSE(0 1 {_num(t0)} {_num(te)} {_num(te)} {_num(bit - te)} {_num(100 * bit)})"]
        for i, s in enumerate(S):
            n, tap = f"s{i}", f"n{i}"
            mod = s["mod"]
            if s["stub"] and v[s["stub"]] * dly >= 0.05e-9:
                L += _ladder(f"stub{i}", tap, n, z0, v[s["stub"]] * dly, 2 * v["cable.r"] * v[s["stub"]], te)
            else:
                L.append(f"Rstub{i} {tap} {n} 1m")
            L.append(f"Rrx{i} {n} 0 {_num(v[f'{mod}.r_in'])}")
            L.append(f"Crx{i} {n} 0 {_num(v[f'{mod}.c_in'])}")
            if s["term"]:
                L.append(f"Rterm{i} {n} 0 {_num(v[f'{mod}.termination'])}")
            if s["powered"] and (s["has_bias"] or s["ext"]):
                L.append(f"Vcc{i} vcc{i} 0 DC {_num(v[f'{mod}.vcc'])}")
                if s["has_bias"]:
                    L.append(f"Rbias{i} vcc{i} {n} {_num(v[f'{mod}.bias'])}")
                if s["ext"]:
                    L.append(f"Rbiasx{i} vcc{i} {n} {_num(v[s['ext']])}")
            if s is drv:
                if low_only:
                    L += [f"Vdrv drv 0 DC {_num(-v[f'{mod}.v_open'])}", f"Sdrv drv {n} ctl 0 SWDRV",
                          f".model SWDRV SW(Ron={_num(v[f'{mod}.r_out'])} Roff=1e9 Vt=0.5 Vh=0.1)"]
                else:
                    vo = v[f"{mod}.v_open"]
                    L += [f"Vdrv drv 0 PULSE({_num(vo)} {_num(-vo)} {_num(t0)} {_num(te)} {_num(te)} "
                          f"{_num(bit - te)} {_num(100 * bit)})", f"Rdrv drv {n} {_num(v[f'{mod}.r_out'])}"]
        for i in range(len(segs)):
            ln = v[f"seg{i}.length"]
            L += _ladder(f"seg{i}", f"n{i}", f"n{i + 1}", z0, max(ln * dly, 0.05e-9), 2 * v["cable.r"] * ln, te)
        step = max(min(te / 4, bit / 2000), 0.2e-9)
        stop = t0 + bit + min(max(3 * bit, 8 * evaluate(v)["tau_s"]), 40 * bit)
        L += [".control", "set noaskquit", f"tran {_num(step)} {_num(stop)}"]
        for i in range(len(S)):
            L += [f"meas tran idle_{i} FIND v(s{i}) AT={_num(0.9 * t0)}",
                  f"meas tran low_{i} FIND v(s{i}) AT={_num(t0 + 0.9 * bit)}",
                  f"meas tran trel_{i} WHEN v(s{i})={_num(thr)} RISE=LAST",
                  f"meas tran vmax_{i} MAX v(s{i})", f"meas tran vmin_{i} MIN v(s{i})"]
        L += ["set wr_singlescale", "set wr_vecnames",
              "wrdata waves.data " + " ".join(f"v(s{i})" for i in range(len(S))), "quit", ".endc", ".end"]
        return "\n".join(L) + "\n"

    def simulated(meas, v):
        n = range(len(S))
        t0 = 2 * bit
        out = {"idle_v": min(meas[f"idle_{i}"] for i in n), "low_v": min(-meas[f"low_{i}"] for i in n)}
        if low_only:
            rel = [meas.get(f"trel_{i}") for i in n]
            out["release_frac"] = BIG if any(r is None for r in rel) else max(r - t0 - bit for r in rel) / bit
        return out

    m.deck, m.simulated = deck, simulated
    m.traces = [labels.get(s["id"], s["id"]) for s in S]
    m.marks = lambda v: [("read as 1 above", thr), ("read as 0 below", -thr)]
    m.window = lambda v: (1.5 * bit, 2 * bit + bit + min(max(3 * bit, 8 * evaluate(v)["tau_s"]), 40 * bit))

    for i, s in enumerate(S):
        mod = s["mod"]
        lines = [(f"{lib.modules[mod].get('name', mod)}", "")]
        if not s["powered"]:
            lines.append(("not powered: no bias from here", "assumed"))
        if s["stub"]:
            lines.append(_line("stub", P[s["stub"]]))
        lines.append(_line("termination", P[f"{mod}.termination"]) if s["term"] else ("termination off", ""))
        if s["has_bias"]:
            lines.append(_line("bias on the module", P[f"{mod}.bias"]))
        if s["ext"]:
            lines.append(_line("added bias", P[s["ext"]]))
        lines.append(_line("receiver", P[f"{mod}.r_in"]))
        lines.append(_line("capacitance", P[f"{mod}.c_in"]))
        if s is drv:
            lines.append(("sends the test bit in the deck", "simulated"))
        m.columns.append({"title": labels.get(s["id"], s["id"]), "lines": lines})
    for i in range(len(segs)):
        m.spans.append({"lines": [_line("", P[f"seg{i}.length"])]})
    m.notes = [f"{baud:,.0f} baud: one bit lasts {fmt(bit, 's')}",
               f"cable '{cable_id}': {P['cable.z0'].text(True)}, {P['cable.delay'].text(True)}, "
               f"{P['cable.r'].text(True)} per conductor",
               "drawn and simulated as A minus B"]
    if low_only:
        m.notes.append("the driver is on only while sending a 0; bias resistors hold a 1 and the idle state")
    return m


# ---------------------------------------------------------------------------
# Pulse to several inputs (a GPS's pulse per second, a sync line)
# ---------------------------------------------------------------------------

HIGH_MARGIN = 0.3   # assumed: volts wanted between the high level and the input threshold
LUMPED_TD = 0.2e-9  # a run shorter than this in delay is drawn as a lump in the deck


def star_waves(vh: float, ro: float, te: float, runs: list[tuple[float, float, float, float, float]]) -> list[dict]:
    """A step of height ``vh`` and edge time ``te`` from a source of resistance ``ro`` into several lines.

    Each run is ``(series resistance, z0, delay, capacitance at the far end, threshold)``. The lines
    are lossless; the waves on each are followed in time (Bergeron's method), so reflections from
    every far end and their effect on the other runs are included. Per run: the highest voltage at
    the far end, and the first and last time it crosses the threshold, counted from the start of
    the edge (``BIG`` when it never does).
    """
    td_min, td_max = min(r[2] for r in runs), max(r[2] for r in runs)
    dt = max(min(te / 10, td_min / 2), td_max / 4000, 1e-12)
    steps = [max(1, round(r[2] / dt)) for r in runs]
    rc_max = max((ro + r[0] + r[1]) * r[3] for r in runs)
    n_total = int(min((te + 30 * td_max + 8 * rc_max) / dt + 50, 250000))
    g = [1 / (r[0] + r[1]) for r in runs]
    g_sum = 1 / ro + sum(g)
    k_cap = [1 - math.exp(-dt / (r[1] * r[3])) if r[3] > 0 else 1.0 for r in runs]
    fwd = [[0.0] * n for n in steps]   # waves travelling out, one slot per time step of delay
    back = [[0.0] * n for n in steps]  # waves travelling back
    v_far = [0.0] * len(runs)
    out = [{"v_max": 0.0, "t_first": BIG, "t_last": BIG, "v_end": 0.0} for _ in runs]
    for n in range(n_total):
        t = n * dt
        vsrc = vh * min(t / te, 1.0) if te > 0 else vh
        b_in = [back[i][n % steps[i]] for i in range(len(runs))]   # arriving at the source end now
        a_in = [fwd[i][n % steps[i]] for i in range(len(runs))]    # arriving at the far end now
        v_s = (vsrc / ro + sum(2 * b * gi for b, gi in zip(b_in, g))) / g_sum
        for i, r in enumerate(runs):
            i_n = (v_s - 2 * b_in[i]) * g[i]
            fwd[i][n % steps[i]] = r[1] * i_n + b_in[i]
            new = v_far[i] + (2 * a_in[i] - v_far[i]) * k_cap[i]
            back[i][n % steps[i]] = new - a_in[i]
            o = out[i]
            if (v_far[i] < r[4]) != (new < r[4]):
                o["t_last"] = t
                if new >= r[4] and o["t_first"] >= BIG:
                    o["t_first"] = t
            o["v_max"] = max(o["v_max"], new)
            v_far[i] = new
    for i, o in enumerate(out):
        o["v_end"] = v_far[i]
        if v_far[i] < runs[i][4]:
            o["t_first"] = o["t_last"] = BIG
    return out



def pulse(link_id: str, link: dict, lib: Library, labels: dict[str, str] | None = None) -> LinkModel:
    """One logic output driving several inputs, each over its own run from the source (a star)."""
    labels = labels or {}
    m = LinkModel(link_id, "pulse", link.get("label", link_id), layout="star")
    P = m.params
    src = link["source"]
    smod = src["module"]
    sport = lib.port(smod, src.get("port", "out"))
    for k in ("v_high", "r_out", "t_edge"):
        _add(P, f"{smod}.{k}", sport[k])
    common = None
    if link.get("series_ohm") is not None:
        common = _add(P, "source.series", q(link["series_ohm"], "ohm", f"{link_id}.series_ohm"))
    runs = []
    for i, run in enumerate(link.get("runs", [])):
        to = run["to"]
        rmod = to["module"]
        rport = lib.port(rmod, to.get("port", "gpio_in"))
        for k in ("v_ih", "v_max", "c_in"):
            _add(P, f"{rmod}.{k}", rport[k])
        cid = run.get("cable", "jumper_pair")
        cable = lib.cable(cid)
        for k in ("z0", "delay", "r"):
            _add(P, f"cable.{cid}.{k}", cable[k])
        rid = to.get("board", f"run{i}")
        r = {"id": rid, "mod": rmod, "cable": cid,
             "len": _add(P, f"run.{rid}.length", q(run["length_m"], "m", f"{link_id}.runs[{i}].length_m")),
             "rs": None}
        if run.get("series_ohm") is not None:
            r["rs"] = _add(P, f"run.{rid}.series", q(run["series_ohm"], "ohm", f"{link_id}.runs[{i}].series_ohm"))
        runs.append(r)
    if not runs:
        raise ModelError(f"link '{link_id}': a pulse link needs at least one entry in 'runs'")
    skew_limit = float(link.get("skew_limit_s", 1e-6))

    def per_run(v):
        vh, te = v[f"{smod}.v_high"], v[f"{smod}.t_edge"]
        ro = v[f"{smod}.r_out"] + (v[common] if common else 0.0)
        rows = []
        for r in runs:
            z0, td = v[f"cable.{r['cable']}.z0"], v[r["len"]] * v[f"cable.{r['cable']}.delay"]
            rows.append({"r": r, "z0": z0, "td": td, "rs": v[r["rs"]] if r["rs"] else 0.0,
                         "vih": v[f"{r['mod']}.v_ih"], "cin": v[f"{r['mod']}.c_in"]})
        return vh, ro, te, rows

    def evaluate(v):
        vh, ro, te, rows = per_run(v)
        waves = star_waves(vh, ro, te, [(x["rs"], x["z0"], x["td"], x["cin"], x["vih"]) for x in rows])
        t = [w["t_first"] for w in waves]
        out = {"high_margin_v": vh - max(x["vih"] for x in rows),
               "peak_over_v": max(w["v_max"] - v[f"{x['r']['mod']}.v_max"] for w, x in zip(waves, rows)),
               "skew_s": max(t) - min(t) if max(t) < BIG else BIG,
               "recross_s": max(w["t_last"] - w["t_first"] for w in waves) if max(t) < BIG else BIG}
        for w, x in zip(waves, rows):
            out[f"arrive.{x['r']['id']}_s"] = w["t_first"]
        return out

    m.evaluate = evaluate
    m.checks = [
        Check("high_margin_v", ">=", HIGH_MARGIN, "V", "the pulse's high level above the inputs' threshold",
              basis="assumed noise margin"),
        Check("peak_over_v", "<=", 0.0, "V", "highest voltage at an input, above that input's limit",
              basis="the inputs' absolute maximum"),
        Check("skew_s", "<=", skew_limit, "s", "difference between the inputs in when they see the edge",
              basis="skew_limit_s in the link, or 1 µs"),
        Check("recross_s", "<=", 1e-9, "s", "time between an input's first and last crossing of its threshold",
              kind="info", basis="one clean edge; whether a second crossing is counted depends on the receiving firmware"),
    ]

    def deck(v, title=""):
        vh, ro, te, rows = per_run(v)
        t0 = 20e-9
        tmax = max([x["td"] for x in rows] + [te])
        stop = t0 + max(40 * tmax, 200e-9)
        L = _header(title, m, v)
        L += [f"Vsrc src 0 PULSE(0 {_num(vh)} {_num(t0)} {_num(te)} {_num(te)} {_num(10 * stop)} {_num(40 * stop)})",
              f"Rout src s {_num(ro)}"]
        for i, x in enumerate(rows):
            a = "s"
            if x["rs"]:
                L.append(f"Rser{i} s a{i} {_num(x['rs'])}")
                a = f"a{i}"
            rline = max(2 * v[f"cable.{x['r']['cable']}.r"] * v[x["r"]["len"]], 1e-3)
            L.append(f"Rline{i} {a} b{i} {_num(rline)}")
            if x["td"] >= LUMPED_TD:
                L.append(f"Tline{i} b{i} 0 rx{i} 0 Z0={_num(x['z0'])} TD={_num(x['td'])}")
            else:
                L.append(f"Lline{i} b{i} rx{i} {_num(max(x['td'] * x['z0'], 1e-12))}")
                L.append(f"Cline{i} rx{i} 0 {_num(max(x['td'] / x['z0'], 1e-15))}")
            L.append(f"Crx{i} rx{i} 0 {_num(x['cin'])}")
            L.append(f"Rrx{i} rx{i} 0 10Meg")
        L += [".control", "set noaskquit", f"tran {_num(max(te / 10, 0.05e-9))} {_num(stop)}"]
        for i, x in enumerate(rows):
            L += [f"meas tran vmax_{i} MAX v(rx{i})", f"meas tran vhigh_{i} FIND v(rx{i}) AT={_num(0.98 * stop)}",
                  f"meas tran tfirst_{i} WHEN v(rx{i})={_num(x['vih'])} RISE=1",
                  f"meas tran tlast_{i} WHEN v(rx{i})={_num(x['vih'])} CROSS=LAST"]
        L += ["set wr_singlescale", "set wr_vecnames",
              "wrdata waves.data v(s) " + " ".join(f"v(rx{i})" for i in range(len(rows))), "quit", ".endc", ".end"]
        return "\n".join(L) + "\n"

    def simulated(meas, v):
        rows = per_run(v)[3]
        n = range(len(rows))
        first = [meas.get(f"tfirst_{i}") for i in n]
        last = [meas.get(f"tlast_{i}") for i in n]
        ok = all(t is not None for t in first + last)
        return {"high_margin_v": min(meas[f"vhigh_{i}"] - rows[i]["vih"] for i in n),
                "peak_over_v": max(meas[f"vmax_{i}"] - v[f"{rows[i]['r']['mod']}.v_max"] for i in n),
                "skew_s": max(first) - min(first) if ok else BIG,
                "recross_s": max(b - a for a, b in zip(first, last)) if ok else BIG}

    m.deck, m.simulated = deck, simulated
    m.traces = ["at the source"] + [labels.get(r["id"], r["id"]) for r in runs]
    m.marks = lambda v: [("threshold", max(v[f"{r['mod']}.v_ih"] for r in runs)),
                         ("input limit", min(v[f"{r['mod']}.v_max"] for r in runs))]

    m.columns.append({"title": labels.get(src.get("board", ""), src.get("board", "source")),
                      "lines": [(lib.modules[smod].get("name", smod), ""), _line("high level", P[f"{smod}.v_high"]),
                                _line("output resistance", P[f"{smod}.r_out"]), _line("edge", P[f"{smod}.t_edge"])]
                      + ([_line("series resistor at the output", P[common])] if common else [])})
    for r in runs:
        lines = [(lib.modules[r["mod"]].get("name", r["mod"]), ""), _line("threshold", P[f"{r['mod']}.v_ih"]),
                 _line("capacitance", P[f"{r['mod']}.c_in"]), _line("limit", P[f"{r['mod']}.v_max"])]
        span = [_line("", P[r["len"]]), (lib.cables[r["cable"]].get("name", r["cable"]), "")]
        if r["rs"]:
            span.insert(0, _line("series", P[r["rs"]]))
        m.columns.append({"title": labels.get(r["id"], r["id"]), "lines": lines})
        m.spans.append({"lines": span})
    m.notes = ["each input has its own run from the source; calculated by following the waves on every run"]
    m.enumerate_limit = 7
    return m


# ---------------------------------------------------------------------------
# Supply feed over a cable
# ---------------------------------------------------------------------------

def feed(link_id: str, link: dict, lib: Library, labels: dict[str, str] | None = None) -> LinkModel:
    """A DC supply, a cable (one or more pairs in parallel), an optional fuse, and one load."""
    labels = labels or {}
    m = LinkModel(link_id, "feed", link.get("label", link_id))
    P = m.params
    src, load = link["source"], link["load"]
    smod, lmod = src["module"], load["module"]
    sport, lport = lib.port(smod, src.get("port", "out")), lib.port(lmod, load.get("port", "VIN"))
    for k in ("volts", "r_out"):
        _add(P, f"{smod}.{k}", sport[k])
    for k in ("v_min", "v_max", "i_typ", "i_peak", "c_bulk"):
        _add(P, f"{lmod}.{k}", lport[k])
    for k in ("i_typ", "i_peak"):  # a link may carry its own load figures
        if link.get(k) is not None:
            P[f"{lmod}.{k}"] = q(link[k], "A", f"{link_id}.{k}")
    cid = link.get("cable", "cat5e_pair")
    cable = lib.cable(cid)
    for k in ("z0", "delay", "r"):
        _add(P, f"cable.{k}", cable[k])
    _add(P, "length", q(link["length_m"], "m", f"{link_id}.length_m"))
    pairs = int(link.get("pairs", 1))
    has_fuse = link.get("fuse_ohm") is not None
    if has_fuse:
        _add(P, "fuse.r", q(link["fuse_ohm"], "ohm", f"{link_id}.fuse_ohm"))

    def parts(v):
        r_loop = v[f"{smod}.r_out"] + (v["fuse.r"] if has_fuse else 0.0) + 2 * v["cable.r"] * v["length"] / pairs
        l_loop = v["cable.z0"] * v["cable.delay"] * v["length"] / pairs
        return r_loop, l_loop

    def evaluate(v):
        r_loop, l_loop = parts(v)
        vs, it, ip = v[f"{smod}.volts"], v[f"{lmod}.i_typ"], max(v[f"{lmod}.i_peak"], v[f"{lmod}.i_typ"])
        v_peak = vs - ip * r_loop
        return {"v_typ": vs - it * r_loop, "v_peak": v_peak,
                "v_dip": v_peak - (ip - it) * math.sqrt(l_loop / v[f"{lmod}.c_bulk"]),
                "v_over": vs - v[f"{lmod}.v_max"], "r_loop_ohm": r_loop, "l_loop_h": l_loop,
                "v_min": v[f"{lmod}.v_min"]}

    m.evaluate = evaluate
    vmin = P[f"{lmod}.v_min"].typ
    m.checks = [
        Check("v_peak", ">=", vmin, "V", "voltage at the load at its peak current", basis="the load's minimum supply"),
        Check("v_dip", ">=", vmin, "V", "lowest voltage at the load when its current steps from typical to peak",
              basis="the load's minimum supply; the formula is an upper bound on the dip"),
        Check("v_over", "<=", 0.0, "V", "the supply's voltage above the load's maximum", basis="the load's maximum supply"),
    ]

    def deck(v, title=""):
        r_loop, l_loop = parts(v)
        it, ip = v[f"{lmod}.i_typ"], max(v[f"{lmod}.i_peak"], v[f"{lmod}.i_typ"])
        cb = v[f"{lmod}.c_bulk"]
        period = 2 * math.pi * math.sqrt(l_loop * cb)
        t0, stop = 20 * period, 80 * period
        L = _header(title, m, v)
        L += [f"Vs src 0 DC {_num(v[f'{smod}.volts'])}", f"Rloop src a {_num(r_loop)}",
              f"Lloop a load {_num(l_loop)}", f"Cbulk load c1 {_num(cb)}", "Resr c1 0 20m",
              f"Iload load 0 PULSE({_num(it)} {_num(ip)} {_num(t0)} 1u 1u {_num(10 * stop)} {_num(40 * stop)})",
              ".control", "set noaskquit", f"tran {_num(period / 200)} {_num(stop)}",
              f"meas tran v_before FIND v(load) AT={_num(0.9 * t0)}", "meas tran v_lowest MIN v(load)",
              f"meas tran v_after FIND v(load) AT={_num(0.98 * stop)}",
              "set wr_singlescale", "set wr_vecnames", "wrdata waves.data v(load)", "quit", ".endc", ".end"]
        return "\n".join(L) + "\n"

    def simulated(meas, v):
        return {"v_peak": meas["v_after"], "v_dip": meas["v_lowest"], "v_typ": meas["v_before"]}

    m.deck, m.simulated = deck, simulated
    m.traces = ["at the load"]
    m.marks = lambda v: [("the load's minimum", v[f"{lmod}.v_min"])]

    def window(v):
        period = 2 * math.pi * math.sqrt(parts(v)[1] * v[f"{lmod}.c_bulk"])
        return 15 * period, 45 * period

    m.window = window
    m.columns = [
        {"title": labels.get(src.get("board", ""), src.get("board", "supply")),
         "lines": [(lib.modules[smod].get("name", smod), ""), _line("output", P[f"{smod}.volts"]),
                   _line("resistance", P[f"{smod}.r_out"])]},
        {"title": labels.get(load.get("board", ""), load.get("board", "load")),
         "lines": [(f"{lib.modules[lmod].get('name', lmod)}, {load.get('port', 'VIN')}", ""),
                   _line("needs at least", P[f"{lmod}.v_min"]), _line("typical", P[f"{lmod}.i_typ"]),
                   _line("peak", P[f"{lmod}.i_peak"]), _line("capacitance", P[f"{lmod}.c_bulk"])]}]
    span = [_line("", P["length"]), (f"{lib.cables[cid].get('name', cid)}, {pairs} pair(s) in parallel", ""),
            _line("per conductor", P["cable.r"])]
    if has_fuse:
        span.append(_line("fuse", P["fuse.r"]))
    m.spans = [{"lines": span}]
    return m


BUILDERS = {"rs485": rs485, "pulse": pulse, "feed": feed}


def build(link_id: str, link: dict, lib: Library, labels: dict[str, str] | None = None) -> LinkModel:
    try:
        builder = BUILDERS[link["type"]]
    except KeyError:
        raise ModelError(f"link '{link_id}': type {link.get('type')!r} has no model; known: {sorted(BUILDERS)}") from None
    return builder(link_id, link, lib, labels)
