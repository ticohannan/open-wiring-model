# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""A system file: boards, the wires on each board, and the links between boards.

::

    {"schema": "wiremodel/1", "name": "...",
     "boards": {"<id>": {"label": "...", "construction": "protoboard with jumpers",
                          "controller": {"module": "teensy41", "label": "Teensy 4.1"},
                          "parts": {"<id>": {"module": "xy485", "label": "XY-485"}},
                          "wires": [{"from": ["controller", "1"], "to": ["rs485", "TXD"], "signal": "tx"}]}},
     "links": {"<id>": {"type": "rs485" | "pulse" | "feed", ...}},
     "modules": {...}, "cables": {...}}

A board is the set of parts around one controller, joined on a protoboard or a
circuit board. ``modules`` and ``cables`` add to the library or replace entries.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import links as linkmodels
from .library import Library
from .links import LinkModel

SCHEMA = "wiremodel/1"


class SystemError_(ValueError):
    pass


def load(path) -> dict:
    system = json.loads(Path(path).read_text(encoding="utf-8"))
    if system.get("schema") != SCHEMA:
        raise SystemError_(f"{path}: schema is {system.get('schema')!r}, expected {SCHEMA!r}")
    return system


def library_for(system: dict, extra_dirs=()) -> Library:
    lib = Library(extra_dirs)
    lib.add(system.get("modules"), system.get("cables"))
    return lib


def fingerprint(system: dict) -> str:
    """SHA-256 of the canonical text: says which system a drawing or deck was made from."""
    text = json.dumps(system, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def board_problems(board_id: str, board: dict) -> list[str]:
    """Wiring faults that show without any electrical model."""
    out = []
    parts = set(board.get("parts", {})) | {"controller"}
    used: dict[tuple[str, str], str] = {}
    for w in board.get("wires", []):
        for end in (w.get("from"), w.get("to")):
            if not (isinstance(end, list) and len(end) == 2):
                out.append(f"board '{board_id}': a wire end must be [part, pin], found {end!r}")
                continue
            if end[0] not in parts:
                out.append(f"board '{board_id}': wire to unknown part '{end[0]}'")
        if isinstance(w.get("from"), list) and len(w["from"]) == 2 and w["from"][0] == "controller":
            key = ("controller", w["from"][1])
            signal = w.get("signal", "")
            if key in used and used[key] != signal and not w.get("shared"):
                out.append(f"board '{board_id}': controller pin {key[1]} carries both '{used[key]}' and '{signal}'")
            used.setdefault(key, signal)
    return out


def problems(system: dict, lib: Library | None = None) -> list[str]:
    lib = lib or library_for(system)
    out = lib.problems()
    boards = system.get("boards", {})
    for bid, board in boards.items():
        out += board_problems(bid, board)
        for pid, part in board.get("parts", {}).items():
            if part.get("module") and part["module"] not in lib.modules:
                out.append(f"board '{bid}': part '{pid}' names unknown module '{part['module']}'")
    for lid, link in system.get("links", {}).items():
        for member in _boards_of(link):
            if member not in boards:
                out.append(f"link '{lid}': unknown board '{member}'")
        try:
            linkmodels.build(lid, link, lib)
        except Exception as e:  # noqa: BLE001 - every fault is reported as text
            out.append(str(e) if str(e).startswith("link") else f"link '{lid}': {e}")
    return out


def _boards_of(link: dict) -> list[str]:
    from .draw import _members
    return _members(link)


def models(system: dict, lib: Library | None = None) -> dict[str, LinkModel]:
    lib = lib or library_for(system)
    labels = {bid: b.get("label", bid) for bid, b in system.get("boards", {}).items()}
    return {lid: linkmodels.build(lid, link, lib, labels) for lid, link in system.get("links", {}).items()}
