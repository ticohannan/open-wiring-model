# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""Command line: ``python -m wiremodel <command>``.

check SYSTEM                     problems in a system file, and each link's verdicts
build SYSTEM FOLDER [--no-sim]   write drawings, decks and the report
current SYSTEM FOLDER            does the folder still match the system file?
proposals CONFIG FOLDER [--write MERGED]   apply a folder of proposals to a JSON configuration
run DECK                         run one deck in ngspice and print its measurements
library                          list the modules and cables known
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import build as build_, ngspice, overlay
from .analyse import number
from .library import Library
from .system import library_for, load


def _check(args) -> int:
    system = load(args.system)
    res = build_.results(system, library_for(system), simulate=False)
    for p in res["problems"]:
        print("PROBLEM:", p)
    bad = bool(res["problems"])
    for lid, r in res["links"].items():
        print(f"{lid} ({r['type']}): {r['label']}")
        for c in r["checks"]:
            if "typ" not in c:
                continue
            print(f"  {c['status']:8} {c['text']}: {number(c['typ'], c['unit'])} typical, "
                  f"{number(c['worst'], c['unit'])} at worst (limit {c['sense']} {number(c['limit'], c['unit'])})")
            if c["status"] != "ok" and c.get("measure_first"):
                print("           measure first:", ", ".join(c["measure_first"]))
            if c["kind"] == "check" and (c["status"] == "fails" or (args.strict and c["status"] == "depends")):
                bad = True
    return 1 if bad else 0


def _build(args) -> int:
    system = load(args.system)
    made = build_.write(system, args.folder, simulate=not args.no_sim)
    print(f"wrote {len(made)} files to {args.folder}" + ("" if ngspice.find() and not args.no_sim else " (ngspice not run)"))
    return 0


def _current(args) -> int:
    reasons = build_.current(load(args.system), args.folder)
    for r in reasons:
        print(r)
    return 1 if reasons else 0


def _proposals(args) -> int:
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    s = overlay.summary(cfg, overlay.load_folder(args.folder))
    for p in s["proposals"]:
        print(f"{p['id']} [{p['status']}] {p['title']}" + (f" ({p['by']}, {p['date']})" if p["by"] else ""))
        for line in p["changes"]:
            print("   ", line)
    for c in s["conflicts"]:
        print("CONFLICT:", c)
    for c in s["stale"]:
        print("STALE:", c)
    if args.write:
        Path(args.write).write_text(json.dumps(s["merged"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("wrote", args.write)
    return 1 if s["conflicts"] or s["stale"] else 0


def _run(args) -> int:
    r = ngspice.run(Path(args.deck))
    if not r["ran"]:
        print("not run:", r["error"])
        print(r["log"][-2000:])
        return 1
    for k, v in sorted(r["measurements"].items()):
        print(f"{k} = {v:.6g}")
    return 0


def _library(args) -> int:
    lib = Library(args.dir or ())
    for mid, m in sorted(lib.modules.items()):
        print(f"module {mid}: {m.get('name', '')} (ports: {', '.join(m.get('ports', {}))})")
    for cid, c in sorted(lib.cables.items()):
        print(f"cable {cid}: {c.get('name', '')}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m wiremodel", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check"); p.add_argument("system"); p.add_argument("--strict", action="store_true"); p.set_defaults(f=_check)
    p = sub.add_parser("build"); p.add_argument("system"); p.add_argument("folder"); p.add_argument("--no-sim", action="store_true"); p.set_defaults(f=_build)
    p = sub.add_parser("current"); p.add_argument("system"); p.add_argument("folder"); p.set_defaults(f=_current)
    p = sub.add_parser("proposals"); p.add_argument("config"); p.add_argument("folder"); p.add_argument("--write"); p.set_defaults(f=_proposals)
    p = sub.add_parser("run"); p.add_argument("deck"); p.set_defaults(f=_run)
    p = sub.add_parser("library"); p.add_argument("--dir", action="append"); p.set_defaults(f=_library)
    args = ap.parse_args(argv)
    return args.f(args)


if __name__ == "__main__":
    sys.exit(main())
