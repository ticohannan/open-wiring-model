# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""Running a deck in ngspice and reading its measurements back.

ngspice is a separate program (https://ngspice.sourceforge.io). It is found on
the PATH or through the environment variable ``NGSPICE``. Without it the decks
are still written and the calculated results stand alone.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

_MEAS = re.compile(r"^\s*([a-z_][a-z0-9_]*)\s*=\s*([-+]?[0-9.]+(?:e[-+]?[0-9]+)?)", re.I)


def find() -> str | None:
    return os.environ.get("NGSPICE") or shutil.which("ngspice") or shutil.which("ngspice_con")


def parse_measurements(text: str) -> dict[str, float]:
    out = {}
    for line in text.splitlines():
        m = _MEAS.match(line)
        if m:
            out[m.group(1).lower()] = float(m.group(2))
    return out


def run(deck: Path, timeout_s: float = 300) -> dict:
    """Run one deck in its own folder. Returns ``{"ran", "measurements", "log", "error"}``."""
    exe = find()
    deck = Path(deck)
    if not exe:
        return {"ran": False, "measurements": {}, "log": "", "error": "ngspice not found"}
    try:
        p = subprocess.run([exe, "-b", deck.name], cwd=deck.parent, capture_output=True, text=True, timeout=timeout_s)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ran": False, "measurements": {}, "log": "", "error": str(e)}
    log = p.stdout + p.stderr
    meas = parse_measurements(log)
    error = "" if meas else f"no measurement in the output (exit code {p.returncode})"
    return {"ran": bool(meas), "measurements": meas, "log": log, "error": error}


def read_waves(path: Path) -> tuple[list[str], list[list[float]]]:
    """Columns written by ``wrdata`` with ``wr_singlescale`` and ``wr_vecnames`` set."""
    lines = Path(path).read_text().split("\n")
    names = lines[0].split()
    rows = [[float(x) for x in ln.split()] for ln in lines[1:] if ln.strip()]
    return names, rows
