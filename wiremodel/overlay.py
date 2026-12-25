# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
"""Proposed changes to a configuration, kept as small files beside it.

A proposal changes only what it names::

    {"proposal": "wiremodel.proposal/1",
     "id": "pps-on-pair-4",
     "title": "PPS to the remote logger over pair 4",
     "by": "Tico", "date": "2026-12-24",
     "status": "open",
     "reason": "one sentence on why",
     "expects": {"devices.pps_b.pins.in": "3"},
     "changes": {"devices": {"pps_b": {"components": [...]}}}}

``changes`` is merged into the configuration: an object is merged key by key, any
other value replaces what was there, and ``null`` removes a key. A list is replaced
whole. ``expects`` names values the proposal was written against (dotted paths);
when the configuration no longer holds them the proposal is reported as stale.
``status`` is ``open``, ``built`` (the hardware matches, ready to fold into the
configuration) or ``withdrawn``; only open and built proposals are applied.

This works on any JSON configuration, not only a wiring model.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

SCHEMA = "wiremodel.proposal/1"
APPLIED = ("open", "built")
_MISSING = object()


class ProposalError(ValueError):
    pass


def load(path) -> dict:
    p = json.loads(Path(path).read_text(encoding="utf-8"))
    if p.get("proposal") != SCHEMA:
        raise ProposalError(f"{path}: 'proposal' is {p.get('proposal')!r}, expected {SCHEMA!r}")
    for key in ("id", "title", "status", "changes"):
        if key not in p:
            raise ProposalError(f"{path}: no '{key}'")
    if p["status"] not in APPLIED + ("withdrawn",):
        raise ProposalError(f"{path}: status {p['status']!r} is not open, built or withdrawn")
    return p


def load_folder(folder) -> list[dict]:
    """Proposals in a folder, in file-name order."""
    folder = Path(folder)
    return [load(f) for f in sorted(folder.glob("*.json"))] if folder.is_dir() else []


def merge_patch(target, patch):
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    out = dict(target) if isinstance(target, dict) else {}
    for k, v in patch.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = merge_patch(out.get(k), v)
    return out


def leaves(patch, prefix="") -> dict[str, object]:
    """Dotted path -> value for everything a patch sets (lists and ``null`` are leaves)."""
    if not isinstance(patch, dict) or not patch:
        return {prefix: patch}
    out = {}
    for k, v in patch.items():
        out.update(leaves(v, f"{prefix}.{k}" if prefix else str(k)))
    return out


def get(cfg, path: str):
    node = cfg
    for part in path.split("."):
        if isinstance(node, list):
            try:
                node = node[int(part)]
            except (ValueError, IndexError):
                return _MISSING
        elif isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return _MISSING
    return node


def conflicts(proposals: list[dict]) -> list[str]:
    """Places two applied proposals both set, to different values."""
    seen: dict[str, tuple[str, object]] = {}
    out = []
    for p in proposals:
        if p["status"] not in APPLIED:
            continue
        for path, value in leaves(p["changes"]).items():
            for other, (pid, val) in seen.items():
                same = other == path
                nested = other.startswith(path + ".") or path.startswith(other + ".")
                if (same and val != value) or nested:
                    out.append(f"'{pid}' and '{p['id']}' both change {min(path, other, key=len)}")
            seen[path] = (p["id"], value)
    return sorted(set(out))


def stale(cfg: dict, proposals: list[dict]) -> list[str]:
    out = []
    for p in proposals:
        if p["status"] not in APPLIED:
            continue
        for path, want in (p.get("expects") or {}).items():
            have = get(cfg, path)
            if have is _MISSING or have != want:
                shown = "nothing" if have is _MISSING else json.dumps(have)
                out.append(f"'{p['id']}' was written for {path} = {json.dumps(want)}; the configuration has {shown}")
    return out


def apply(cfg: dict, proposals: list[dict]) -> dict:
    out = copy.deepcopy(cfg)
    for p in proposals:
        if p["status"] in APPLIED:
            out = merge_patch(out, p["changes"])
    return out


def diff(a, b, prefix="") -> list[tuple[str, object, object]]:
    """Differences as (dotted path, old, new); a missing side is ``None``."""
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            out += diff(a.get(k), b.get(k), f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            out += diff(x, y, f"{prefix}.{i}")
    elif a != b:
        out.append((prefix, a, b))
    return out


def _short(v) -> str:
    if v is None:
        return "nothing"
    if isinstance(v, dict) and "label" in v and ("typ" in v or "min" in v):
        from .quantity import q
        try:
            return q(v).text(True).strip()
        except ValueError:
            pass
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= 90 else s[:87] + "..."


def describe(old: dict, new: dict) -> list[str]:
    """One plain line per difference: ``links.rs485.stations.0.termination: true -> false``."""
    return [f"{path}: {_short(a)} -> {_short(b)}" for path, a, b in diff(old, new)]


def summary(cfg: dict, proposals: list[dict]) -> dict:
    """Everything a reader needs about a set of proposals against one configuration."""
    merged = apply(cfg, proposals)
    per = []
    for p in proposals:
        row = {k: p.get(k, "") for k in ("id", "title", "by", "date", "status", "reason")}
        row["changes"] = describe(cfg, merge_patch(cfg, p["changes"])) if p["status"] in APPLIED else []
        per.append(row)
    return {"proposals": per, "conflicts": conflicts(proposals), "stale": stale(cfg, proposals),
            "changes": describe(cfg, merged), "merged": merged}
