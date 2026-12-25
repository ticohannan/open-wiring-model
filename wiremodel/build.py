# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""Everything that is made from a system file, written into one folder.

``system.svg``, ``board-<id>.svg``, ``link-<id>.svg``   drawings
``decks/<link>__typ.cir``, ``decks/<link>__worst.cir``  ngspice decks
``report.md``    checks, what to measure first, every quantity with its label
``results.json`` the same as data, with the system's fingerprint

Nothing in the folder is edited by hand. ``current`` says whether the folder still
matches the system file.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from . import draw, ngspice
from .analyse import analyse, number, worst_case
from .system import fingerprint, library_for, models, problems


def _simulate(model, values: dict, deck_text: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        deck = Path(tmp) / "deck.cir"
        deck.write_text(deck_text, encoding="utf-8")
        run = ngspice.run(deck, timeout_s=120)
        if not run["ran"]:
            return {"ran": False, "error": run["error"]}
        try:
            out = {"ran": True, "values": model.simulated(run["measurements"], values)}
        except KeyError as e:
            return {"ran": False, "error": f"measurement {e} missing from the output"}
        waves = Path(tmp) / "waves.data"
        if waves.exists():
            out["waves"] = _thin(ngspice.read_waves(waves)[1], model.window(values))
        return out


def _thin(rows: list[list[float]], window, most: int = 1200) -> list[list[float]]:
    """The rows inside the window, thinned for drawing: per bucket of time the first row and the
    rows holding each column's lowest and highest value, so that a short spike is kept."""
    if window:
        rows = [r for r in rows if window[0] <= r[0] <= window[1]] or rows
    if len(rows) <= most:
        return rows
    size = len(rows) / (most / 4)
    out, i = [], 0.0
    while int(i) < len(rows):
        bucket = rows[int(i):int(i + size)] or [rows[int(i)]]
        keep = {0, len(bucket) - 1}
        for col in range(1, len(bucket[0])):
            vals = [r[col] for r in bucket]
            keep |= {vals.index(min(vals)), vals.index(max(vals))}
        out += [bucket[k] for k in sorted(keep)]
        i += size
    return out


def results(system: dict, lib=None, simulate: bool = True) -> dict:
    lib = lib or library_for(system)
    out = {"schema": "wiremodel.results/1", "name": system.get("name", ""), "fingerprint": fingerprint(system),
           "problems": problems(system, lib), "ngspice": bool(ngspice.find()) and simulate, "links": {}, "decks": {}, "waves": {}}
    if any(p.startswith("link") for p in out["problems"]):
        return out
    for lid, model in models(system, lib).items():
        res = analyse(model)
        which, worst = worst_case(model, res)
        decks = {"typ": model.deck(model.typ(), f"{model.label}: typical values"),
                 "worst": model.deck(worst, f"{model.label}: values that give the least margin on '{which}'")}
        res["simulated"] = {}
        if out["ngspice"]:
            for corner, values in (("typ", model.typ()), ("worst", worst)):
                sim = _simulate(model, values, decks[corner])
                waves = sim.pop("waves", None)
                if waves:
                    out["waves"].setdefault(lid, {})[corner] = {"rows": waves, "marks": model.marks(values)}
                res["simulated"][corner] = sim
        res.pop("worst_values")
        res["worst_deck_for"] = which
        res["params"] = {k: v.as_dict() for k, v in model.params.items()}
        out["links"][lid] = res
        out["decks"][lid] = decks
    return out


def _table(rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join("---" for _ in rows[0]) + " |"]
    return out + ["| " + " | ".join(r) + " |" for r in rows[1:]]


def report_md(system: dict, res: dict, lib=None) -> str:
    lib = lib or library_for(system)
    L = [f"# {system.get('name', 'System')}: wiring model report", "",
         "Made from the system file by `python -m wiremodel build`; not edited by hand. "
         f"System fingerprint `{res['fingerprint'][:12]}`.", ""]
    if res["problems"]:
        L += ["## Problems", ""] + [f"- {p}" for p in res["problems"]] + [""]
    if not res["ngspice"]:
        L += ["ngspice was not run for this report: results are calculated only. The decks are in `decks/`.", ""]
    L += ["![system](system.svg)", ""]
    ms = models(system, lib) if res["links"] else {}
    for lid, r in res["links"].items():
        model = ms[lid]
        L += [f"## Link: {r['label']} (`{lid}`, {r['type']})", "", f"![{lid}](link-{lid}.svg)", ""]
        rows = [["Check", "Limit", "Typical", "Worst", "Simulated (typical / worst deck)", "Verdict"]]
        for c in r["checks"]:
            sim = []
            for corner in ("typ", "worst"):
                s = r["simulated"].get(corner)
                if s and s.get("ran") and c["check"] in s["values"]:
                    sim.append(number(s["values"][c["check"]], c["unit"]))
                else:
                    sim.append("not run")
            verdict = c["status"] if c["kind"] != "info" else \
                {"ok": "within", "depends": "may be over", "fails": "over"}.get(c["status"], c["status"]) + " (for information)"
            rows.append([c["text"], f"{c['sense']} {number(c['limit'], c['unit'])}",
                         number(c["typ"], c["unit"]) if "typ" in c else "",
                         number(c["worst"], c["unit"]) if "worst" in c else "", " / ".join(sim), verdict])
        L += _table(rows) + [""]
        for c in r["checks"]:
            if c["kind"] == "check" and c["status"] in ("depends", "fails") and c.get("measure_first"):
                L.append(f"- **{c['text']}** is {c['status']}. Measure first, largest effect first: "
                         + ", ".join(f"`{n}`" for n in c["measure_first"]) + ".")
        L += ["", "Limits: " + "; ".join(f"{c['text']}: {c['basis']}" for c in r["checks"] if c["basis"]) + ".", ""]
        rows = [["Quantity", "Value", "Range", "Label", "Source or note"]]
        for name, quantity in sorted(model.params.items()):
            from .quantity import fmt
            rng = f"{fmt(quantity.min, quantity.unit)} to {fmt(quantity.max, quantity.unit)}" if quantity.spread else ""
            rows.append([f"`{name}`", fmt(quantity.typ, quantity.unit), rng, quantity.label,
                         "; ".join(x for x in (quantity.source, quantity.date, quantity.note) if x)])
        L += _table(rows) + [""]
        if res["waves"].get(lid):
            L += [f"![{lid} simulated](waves-{lid}.svg)", ""]
        L += [f"Decks: `decks/{lid}__typ.cir`, `decks/{lid}__worst.cir`. The worst deck uses the values that give the least "
              f"margin on `{r['worst_deck_for']}`, so its figures for the other checks are not their worst.", ""]
    if system.get("boards"):
        L += ["## Boards", ""]
        for bid, board in system["boards"].items():
            if board.get("parts") or board.get("wires"):
                L += [f"![{bid}](board-{bid}.svg)", ""]
    return "\n".join(L).rstrip() + "\n"


def files(system: dict, lib=None, simulate: bool = True) -> dict[str, str]:
    """Relative path -> text of every output."""
    from .system import board_problems
    lib = lib or library_for(system)
    res = results(system, lib, simulate)
    out = {}
    ms = models(system, lib) if res["links"] else {}
    out["system.svg"] = draw.system_svg(system, res["links"])
    for bid, board in system.get("boards", {}).items():
        if not board.get("parts") and not board.get("wires"):
            continue
        out[f"board-{bid}.svg"] = draw.board_svg(bid, board, lib, board_problems(bid, board))
    for lid, model in ms.items():
        out[f"link-{lid}.svg"] = draw.link_svg(model, res["links"][lid])
        for corner, text in res["decks"][lid].items():
            out[f"decks/{lid}__{corner}.cir"] = text
        if res["waves"].get(lid):
            out[f"waves-{lid}.svg"] = draw.waves_svg(model, res["waves"][lid], res["links"][lid]["worst_deck_for"])
    out["report.md"] = report_md(system, res, lib)
    slim = {k: v for k, v in res.items() if k not in ("decks", "waves")}
    out["results.json"] = json.dumps(slim, indent=1, ensure_ascii=False) + "\n"
    return out


def write(system: dict, folder, lib=None, simulate: bool = True) -> list[str]:
    folder = Path(folder)
    made = files(system, lib, simulate)
    if (folder / "decks").is_dir():
        shutil.rmtree(folder / "decks")
    for rel, text in made.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return sorted(made)


def current(system: dict, folder) -> list[str]:
    """Reasons the folder does not match the system file; an empty list means it does."""
    path = Path(folder) / "results.json"
    if not path.exists():
        return [f"{path} is missing: run the build"]
    have = json.loads(path.read_text(encoding="utf-8")).get("fingerprint")
    want = fingerprint(system)
    return [] if have == want else [f"{folder} was made from another version of the system file "
                                    f"({str(have)[:12]}, now {want[:12]}): run the build again"]
