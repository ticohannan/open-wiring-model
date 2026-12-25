# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""Drawings as SVG text, with no outside resources.

``system_svg``  every board and the links between them, one lane per link
``board_svg``   one board: the controller's pins, the parts around it, each wire
``link_svg``    one link as its model sees it: stations, cable, every quantity

A value's colour says where it comes from: dark for documented, green for
measured, blue for calculated or simulated, orange with a question mark for
assumed.
"""

from __future__ import annotations

from html import escape

from .links import LinkModel

INK, GREY, LINE, PAPER = "#1f2933", "#52606d", "#9aa5b1", "#ffffff"
COLOUR = {"": INK, "documented": INK, "measured": "#1b7a3d", "calculated": "#1d5fa8", "simulated": "#1d5fa8",
          "assumed": "#b35c00"}
STATUS = {"ok": "#1b7a3d", "depends": "#b35c00", "fails": "#b42318", "simulated only": GREY, "": GREY}
CHAR = 6.1  # width of one character at 11 px, near enough for boxes


def _t(x, y, s, size=11, fill=INK, weight="normal", anchor="start", style="normal") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'font-style="{style}" text-anchor="{anchor}">{escape(str(s))}</text>')


def _svg(w: float, h: float, body: list[str], title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" '
            f'height="{h:.0f}" font-family="Helvetica, Arial, sans-serif" role="img">'
            f"<title>{escape(title)}</title>"
            f'<rect width="{w:.0f}" height="{h:.0f}" fill="{PAPER}"/>' + "".join(body) + "</svg>\n")


def _box(x, y, w, h, stroke=LINE, fill="#f5f7fa", dash="") -> str:
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="5" fill="{fill}" stroke="{stroke}"{d}/>'


def _legend(x, y) -> list[str]:
    out, cx = [], x
    for name, label in (("documented", "documented"), ("measured", "measured"), ("calculated", "calculated or simulated"),
                        ("assumed", "assumed ?")):
        out.append(_t(cx, y, label, 10, COLOUR[name], style="italic" if name == "assumed" else "normal"))
        cx += len(label) * 5.6 + 18
    return out


def _lines(x, y, lines, size=11) -> list[str]:
    out = []
    for i, (text, label) in enumerate(lines):
        out.append(_t(x, y + i * (size + 4), text.strip(), size, COLOUR.get(label, INK),
                      style="italic" if label == "assumed" else "normal"))
    return out


def _width(lines, title="") -> float:
    return max([len(title) * 7.2] + [len(t.strip()) * CHAR for t, _ in lines]) + 20


# ---------------------------------------------------------------------------

def link_svg(model: LinkModel, result: dict | None = None) -> str:
    """One link: its stations as boxes, the cable between them, and the verdict of each check."""
    cols, spans = model.columns, model.spans
    body = [_t(16, 24, f"{model.label}", 15, weight="bold"), _t(16, 41, f"link '{model.id}', model: {model.type}", 10, GREY)]
    top = 60
    widths = [max(_width(c["lines"], c["title"]), 150) for c in cols]
    heights = [34 + 15 * len(c["lines"]) for c in cols]
    if model.layout == "star":
        src_w, src_h = widths[0], heights[0]
        span_w = max(_width(s["lines"]) for s in spans) + 30
        rx = 16 + src_w + span_w
        y = top
        rows = []
        for c, w, h, s in zip(cols[1:], widths[1:], heights[1:], spans):
            hh = max(h, 15 * len(s["lines"]) + 30)
            rows.append((y, hh))
            body.append(_box(rx, y, w, h))
            body.append(_t(rx + 10, y + 18, c["title"], 12, weight="bold"))
            body += _lines(rx + 10, y + 36, c["lines"])
            y += hh + 16
        total_h = y - top
        sy = top + max(0, (total_h - 16 - src_h) / 2)
        body.append(_box(16, sy, src_w, src_h))
        body.append(_t(26, sy + 18, cols[0]["title"], 12, weight="bold"))
        body += _lines(26, sy + 36, cols[0]["lines"])
        for (ry, hh), s in zip(rows, spans):
            x1, y1, x2, y2 = 16 + src_w, sy + src_h / 2, rx, ry + 22
            mid = x1 + 14
            body.append(f'<path d="M{x1:.1f},{y1:.1f} H{mid:.1f} V{y2:.1f} H{x2:.1f}" fill="none" stroke="{INK}" stroke-width="1.6"/>')
            body += _lines(mid + 8, y2 + 15, s["lines"], 10)
        width = rx + max(widths[1:]) + 16
        bottom = top + total_h
    else:
        gap = [max(_width(s["lines"]) + 16, 90) for s in spans] + [0]
        x, xs = 16.0, []
        box_h = max(heights)
        for w, g in zip(widths, gap):
            xs.append(x)
            x += w + g
        width = x + 16
        bus_y = top + box_h + 34
        for c, w, bx in zip(cols, widths, xs):
            body.append(_box(bx, top, w, box_h))
            body.append(_t(bx + 10, top + 18, c["title"], 12, weight="bold"))
            body += _lines(bx + 10, top + 36, c["lines"])
            cx = bx + w / 2
            body.append(f'<line x1="{cx:.1f}" y1="{top + box_h:.1f}" x2="{cx:.1f}" y2="{bus_y:.1f}" stroke="{INK}" stroke-width="1.6"/>')
            body.append(f'<circle cx="{cx:.1f}" cy="{bus_y:.1f}" r="3.5" fill="{INK}"/>')
        for i, s in enumerate(spans):
            x1, x2 = xs[i] + widths[i] / 2, xs[i + 1] + widths[i + 1] / 2
            body.append(f'<line x1="{x1:.1f}" y1="{bus_y:.1f}" x2="{x2:.1f}" y2="{bus_y:.1f}" stroke="{INK}" stroke-width="2.4"/>')
            for j, (text, label) in enumerate(s["lines"]):
                body.append(_t((x1 + x2) / 2, bus_y + 17 + 13 * j, text.strip(), 10, COLOUR.get(label, INK), anchor="middle",
                               style="italic" if label == "assumed" else "normal"))
        bottom = bus_y + 20 + 13 * max([len(s["lines"]) for s in spans] + [0])
    y = bottom + 16
    for note in model.notes:
        body.append(_t(16, y, note, 10, GREY))
        y += 14
    if result:
        from .analyse import number
        y += 8
        body.append(_t(16, y, "Checks (calculated)", 12, weight="bold"))
        y += 17
        for r in result["checks"]:
            if "typ" not in r:
                line = f"{r['text']}: from the simulation only"
            else:
                word = r["status"].upper() if r["kind"] == "check" else "FOR INFORMATION"
                line = (f"{word}: {r['text']}: {number(r['typ'], r['unit'])} typical, "
                        f"{number(r['worst'], r['unit'])} at worst; limit {r['sense']} {number(r['limit'], r['unit'])}")
            body.append(_t(16, y, line, 10.5, STATUS.get(r["status"], GREY) if r["kind"] == "check" else GREY))
            y += 15
            width = max(width, len(line) * 5.7 + 32)
    y += 6
    body += _legend(16, y)
    width = max(width, 560)
    return _svg(width, y + 14, body, f"{model.label}: link drawing")


# ---------------------------------------------------------------------------

RAILS = ("GND", "3.3V", "3V3", "5V", "VIN", "VUSB", "VBAT")
WIRE_COLOURS = ("#1f2933", "#1d5fa8", "#8a2be2", "#0b7a75", "#a8324a", "#6b5b00", "#3f51b5", "#00695c")


def board_svg(board_id: str, board: dict, lib, problems: list[str] | None = None) -> str:
    """One board: the controller with the pins in use on the left, each part on the right, one line per wire.

    Supply and ground are written as a tag at the part's pin, not drawn as wires.
    """
    ctrl = board.get("controller", {})
    wires = board.get("wires", [])
    parts = board.get("parts", {})

    def is_rail(w):
        return w["from"][0] == "controller" and str(w["from"][1]).upper() in RAILS

    signal = [w for w in wires if w["from"][0] == "controller" and not is_rail(w)]
    pins = []
    for w in signal:
        if w["from"][1] not in pins:
            pins.append(w["from"][1])
    part_pins: dict[str, list[str]] = {p: [] for p in parts}
    notes: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for w in wires:
        end = w["to"]
        if end[0] in part_pins:
            if end[1] not in part_pins[end[0]]:
                part_pins[end[0]].append(end[1])
            extra = notes.setdefault((end[0], end[1]), [])
            if is_rail(w):
                extra.append((f"from {w['from'][1]}", ""))
            if w.get("via"):
                extra.append((w["via"], w.get("label", "")))
    row, top, ctrl_w = 20, 74, 130
    ctrl_h = max(row * len(pins) + 20, 60)
    lane = 250 + 12 * len(signal)
    px = 16 + ctrl_w + lane
    longest = max([24] + [len(pin) + 3 + sum(len(t) + 3 for t, _ in notes.get((pid, pin), []))
                          for pid in parts for pin in part_pins[pid]])
    part_w = max(220, longest * CHAR + 24)
    body = [_t(16, 24, board.get("label", board_id), 15, weight="bold"),
            _t(16, 41, f"board '{board_id}', built on {board.get('construction', 'not stated')}", 10, GREY)]
    body.append(_box(16, top, ctrl_w, ctrl_h))
    body.append(_t(26, top - 8, ctrl.get("label") or lib.modules.get(ctrl.get("module", ""), {}).get("name", "controller"),
                   12, weight="bold"))
    pin_y = {}
    for i, p in enumerate(pins):
        y = top + 22 + i * row
        pin_y[p] = y
        body.append(_t(16 + ctrl_w - 8, y + 4, p, 11, anchor="end"))
        body.append(f'<circle cx="{16 + ctrl_w:.1f}" cy="{y:.1f}" r="2.5" fill="{INK}"/>')
    y = top
    end_y = {}
    for pid, p in parts.items():
        n = max(len(part_pins[pid]), 1)
        h = row * n + 30
        body.append(_box(px, y, part_w, h, dash="5 3" if p.get("blackbox") else ""))
        body.append(_t(px + 8, y + 15, p.get("label", pid), 11, weight="bold"))
        for i, pin in enumerate(part_pins[pid]):
            yy = y + 32 + i * row
            end_y[(pid, pin)] = yy
            body.append(_t(px + 8, yy + 4, pin, 11))
            x = px + 8 + (len(pin) + 2) * CHAR
            for text, label in notes.get((pid, pin), []):
                body.append(_t(x, yy + 4, text, 10, COLOUR.get(label, GREY) if label else GREY,
                               style="italic" if label == "assumed" else "normal"))
                x += (len(text) + 3) * 5.6
            body.append(f'<circle cx="{px:.1f}" cy="{yy:.1f}" r="2.5" fill="{INK}"/>')
        y += h + 12
    for i, w in enumerate(signal):
        a, b = w["from"], w["to"]
        if tuple(b) not in end_y:
            continue
        y1, y2 = pin_y[a[1]], end_y[tuple(b)]
        x1, x2 = 16 + ctrl_w, px
        xm = x1 + 20 + (i + 1) * (lane - 40) / (len(signal) + 1)
        colour = WIRE_COLOURS[i % len(WIRE_COLOURS)]
        dash = ' stroke-dasharray="6 3"' if w.get("label") == "assumed" else ""
        body.append(f'<path d="M{x1:.1f},{y1:.1f} H{xm:.1f} V{y2:.1f} H{x2:.1f}" fill="none" stroke="{colour}" '
                    f'stroke-width="1.4"{dash}/>')
    bottom = max(top + ctrl_h, y) + 8
    body.append(_t(16, bottom + 6, "dashed wire: its pin or part is assumed; dashed box: a part described by its ports only",
                   10, GREY))
    bottom += 18
    width = px + part_w + 16
    for prob in problems or []:
        body.append(_t(16, bottom + 4, "PROBLEM: " + prob, 10.5, STATUS["fails"]))
        bottom += 15
        width = max(width, len(prob) * 5.8 + 90)
    return _svg(max(width, 560), bottom + 8, body, f"{board.get('label', board_id)}: board drawing")


# ---------------------------------------------------------------------------

def system_svg(system: dict, results: dict[str, dict] | None = None) -> str:
    """Every board in a row and one lane per link, with a dot where a board takes part."""
    boards = system.get("boards", {})
    links = system.get("links", {})
    results = results or {}
    bw, gap, top = 170, 22, 62
    body = [_t(16, 24, system.get("name", "System"), 15, weight="bold"),
            _t(16, 41, "boards and the links between them", 10, GREY)]
    bx = {}
    for i, (bid, b) in enumerate(boards.items()):
        x = 16 + i * (bw + gap)
        bx[bid] = x + bw / 2
        body.append(_box(x, top, bw, 54))
        body.append(_t(x + 10, top + 19, b.get("label", bid), 12, weight="bold"))
        body.append(_t(x + 10, top + 34, (b.get("controller") or {}).get("label", ""), 10, GREY))
        body.append(_t(x + 10, top + 47, b.get("construction", ""), 10, GREY))
    width = 16 + len(boards) * (bw + gap) + 300
    y = top + 54 + 30
    for lid, link in links.items():
        members = [m for m in _members(link) if m in bx]
        status = _worst_status(results.get(lid))
        colour = STATUS.get(status, INK) if status else INK
        if members:
            xs = [bx[m] for m in members]
            body.append(f'<line x1="{min(xs):.1f}" y1="{y:.1f}" x2="{max(xs):.1f}" y2="{y:.1f}" stroke="{colour}" stroke-width="2.4"/>')
            for m in members:
                body.append(f'<line x1="{bx[m]:.1f}" y1="{top + 54:.1f}" x2="{bx[m]:.1f}" y2="{y:.1f}" stroke="{LINE}" stroke-dasharray="2 3"/>')
                body.append(f'<circle cx="{bx[m]:.1f}" cy="{y:.1f}" r="4" fill="{colour}"/>')
        text = f"{link.get('label', lid)} ({link.get('type')})" + (f": {status}" if status else "")
        body.append(_t(16 + len(boards) * (bw + gap), y + 4, text, 11, colour))
        y += 28
    return _svg(width, y + 6, body, f"{system.get('name', 'System')}: system drawing")


def _members(link: dict) -> list[str]:
    out = [s.get("board") for s in link.get("stations", [])]
    for key in ("source", "load"):
        if isinstance(link.get(key), dict):
            out.append(link[key].get("board"))
    out += [r.get("to", {}).get("board") for r in link.get("runs", [])]
    return [m for m in out if m]


def _worst_status(result: dict | None) -> str:
    if not result:
        return ""
    order = ["fails", "depends", "ok"]
    seen = [r["status"] for r in result["checks"] if r["kind"] == "check" and r["status"] in order]
    return min(seen, key=order.index) if seen else ""


# ---------------------------------------------------------------------------

def waves_svg(model: LinkModel, waves: dict[str, dict], worst_for: str = "") -> str:
    """The voltages a link's decks gave, one panel per deck, with the levels that matter drawn in."""
    from .quantity import fmt
    pw, ph, left, gap = 620, 190, 62, 58
    titles = {"typ": "typical values", "worst": f"values with the least margin on '{worst_for}'" if worst_for else "worst case"}
    body = [_t(16, 24, f"{model.label}: simulated", 15, weight="bold"),
            _t(16, 41, "voltages from the ngspice decks; dashed lines are the levels the checks use", 10, GREY)]
    y0 = 64
    for corner, data in waves.items():
        rows, marks = data["rows"], data["marks"]
        t0, t1 = rows[0][0], rows[-1][0]
        vals = [x for r in rows for x in r[1:]] + [m[1] for m in marks]
        lo, hi = min(vals), max(vals)
        pad = (hi - lo) * 0.06 or 0.1
        lo, hi = lo - pad, hi + pad

        def X(t, t0=t0, t1=t1):
            return left + (t - t0) / ((t1 - t0) or 1) * pw

        def Y(v, lo=lo, hi=hi, y0=y0):
            return y0 + ph - (v - lo) / (hi - lo) * ph

        body.append(_t(left, y0 - 8, titles.get(corner, corner), 11, weight="bold"))
        body.append(f'<rect x="{left}" y="{y0}" width="{pw}" height="{ph}" fill="#fbfcfd" stroke="{LINE}"/>')
        for k in range(5):
            v = lo + (hi - lo) * k / 4
            body.append(f'<line x1="{left}" y1="{Y(v):.1f}" x2="{left + pw}" y2="{Y(v):.1f}" stroke="#e4e7eb"/>')
            body.append(_t(left - 6, Y(v) + 4, f"{v:.2f} V", 9.5, GREY, anchor="end"))
            t = t0 + (t1 - t0) * k / 4
            body.append(_t(X(t), y0 + ph + 14, fmt(t - t0, "s"), 9.5, GREY, anchor="middle"))
        for label, level in marks:
            body.append(f'<line x1="{left}" y1="{Y(level):.1f}" x2="{left + pw}" y2="{Y(level):.1f}" stroke="{STATUS["fails"]}" '
                        f'stroke-dasharray="5 4" stroke-width="1"/>')
            body.append(_t(left + pw - 4, Y(level) - 3, f"{label}: {fmt(level, 'V')}", 9.5, STATUS["fails"], anchor="end"))
        for col in range(1, len(rows[0])):
            pts = " ".join(f"{X(r[0]):.1f},{Y(r[col]):.1f}" for r in rows)
            colour = WIRE_COLOURS[(col - 1) % len(WIRE_COLOURS)]
            body.append(f'<polyline points="{pts}" fill="none" stroke="{colour}" stroke-width="1.3"/>')
            name = model.traces[col - 1] if col - 1 < len(model.traces) else f"trace {col}"
            body.append(f'<line x1="{left + pw + 14}" y1="{y0 + 4 + 16 * col:.1f}" x2="{left + pw + 34}" y2="{y0 + 4 + 16 * col:.1f}" '
                        f'stroke="{colour}" stroke-width="2"/>')
            body.append(_t(left + pw + 40, y0 + 8 + 16 * col, name, 10.5))
        y0 += ph + gap
    return _svg(left + pw + 230, y0 - 20, body, f"{model.label}: simulated voltages")
