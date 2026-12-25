# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""Module and cable descriptions, loaded from JSON.

A module is a board or part treated as a black box: only its ports are described,
each by the few electrical quantities a link model needs. ``modules.json`` and
``cables.json`` in a library folder map ids to descriptions. The folder shipped
with the package is loaded first; a project's own folders and a system file's
``modules`` and ``cables`` sections add to it or replace entries.
"""

from __future__ import annotations

import json
from pathlib import Path

from .quantity import Q, q

BUILTIN = Path(__file__).parent / "library"
_TEXT_KEYS = {"kind", "drive", "drive_note", "note", "failsafe", "failsafe_note"}


class Library:
    def __init__(self, extra_dirs=()):
        self.modules: dict[str, dict] = {}
        self.cables: dict[str, dict] = {}
        for folder in [BUILTIN, *map(Path, extra_dirs)]:
            self.add_folder(folder)

    def add_folder(self, folder: Path) -> None:
        for name, target in (("modules.json", self.modules), ("cables.json", self.cables)):
            f = folder / name
            if f.exists():
                target.update(json.loads(f.read_text(encoding="utf-8")))

    def add(self, modules: dict | None = None, cables: dict | None = None) -> None:
        self.modules.update(modules or {})
        self.cables.update(cables or {})

    def port(self, module_id: str, port_id: str) -> dict:
        """A port with its quantities turned into :class:`Q` objects."""
        try:
            module = self.modules[module_id]
        except KeyError:
            raise KeyError(f"unknown module '{module_id}'; known: {sorted(self.modules)}") from None
        try:
            raw = module["ports"][port_id]
        except KeyError:
            raise KeyError(f"module '{module_id}' has no port '{port_id}'; it has {sorted(module['ports'])}") from None
        return {k: (v if k in _TEXT_KEYS else q(v, where=f"{module_id}.{port_id}.{k}")) for k, v in raw.items()}

    def cable(self, cable_id: str) -> dict[str, Q]:
        try:
            raw = self.cables[cable_id]
        except KeyError:
            raise KeyError(f"unknown cable '{cable_id}'; known: {sorted(self.cables)}") from None
        return {k: q(raw[k], where=f"{cable_id}.{k}") for k in ("z0", "delay", "r")}

    def problems(self) -> list[str]:
        """Entries that cannot be read, as text; an empty list means the library is sound."""
        out = []
        for mid, module in self.modules.items():
            for pid in module.get("ports", {}):
                try:
                    self.port(mid, pid)
                except Exception as e:  # noqa: BLE001 - every fault is reported as text
                    out.append(str(e))
        for cid in self.cables:
            try:
                self.cable(cid)
            except Exception as e:  # noqa: BLE001
                out.append(str(e))
        return out
