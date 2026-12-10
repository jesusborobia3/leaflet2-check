"""Cambios de nivel entre dos pasadas de la prueba de carga (para el RSS).

  python -m l2i events <probe anterior> <probe nuevo> data/events.json [--date AAAA-MM-DD]
"""
from __future__ import annotations

import json
from datetime import date as _date
from pathlib import Path

MAX_EVENTS = 300


def _results(probe: dict | None) -> dict:
    return (probe or {}).get("results") or {}


def _state(r: dict | None) -> tuple:
    if not r:
        return (None, None, None, None)
    nxt = r.get("next") or {}
    return (r.get("level"), r.get("version"), nxt.get("level"), nxt.get("version"))


def diff(old: dict | None, new: dict, names: dict[str, str] | None = None, day: str | None = None) -> list[dict]:
    """Un evento por plugin cuyo nivel (o el de su previa) cambia.

    Sin pasada anterior no hay eventos: la primera pasada no es una noticia por plugin.
    Los plugins que desaparecen de la lista oficial no generan evento.
    """
    if not old or not _results(old):
        return []
    names = names or {}
    day = day or _date.today().isoformat()
    o, n = _results(old), _results(new)
    # Mientras la pasada anterior no cubría ni la mitad, los plugins nuevos son relleno, no noticia.
    filling = len(o) < len(n) / 2
    out = []
    for pid in sorted(n):
        a, b = o.get(pid), n[pid]
        if a is None:
            if filling or b.get("level") in (None, "not-on-npm"):
                continue
            kind = "new"
        elif (_state(a)[0], _state(a)[2]) == (_state(b)[0], _state(b)[2]):
            continue
        else:
            kind = "changed"
        out.append({
            "date": day,
            "id": pid,
            "name": names.get(pid, pid),
            "kind": kind,
            "from": _state(a)[0],
            "to": b.get("level"),
            "version": b.get("version"),
            "next_from": _state(a)[2],
            "next_to": (b.get("next") or {}).get("level"),
            "next_version": (b.get("next") or {}).get("version"),
            "leaflet_from": (old or {}).get("leaflet"),
            "leaflet": new.get("leaflet"),
        })
    return out


def merge(existing: list[dict], new_events: list[dict]) -> list[dict]:
    """Los nuevos delante; sin duplicados exactos; como mucho MAX_EVENTS."""
    seen, out = set(), []
    for e in new_events + existing:
        k = json.dumps(e, sort_keys=True)
        if k in seen:
            continue
        seen.add(k)
        out.append(e)
    return out[:MAX_EVENTS]


def run(old_path: Path, new_path: Path, events_path: Path, catalog_path: Path | None, day: str | None) -> int:
    old = json.loads(old_path.read_text(encoding="utf-8")) if old_path.exists() else None
    new = json.loads(new_path.read_text(encoding="utf-8"))
    names = {}
    if catalog_path and catalog_path.exists():
        names = {r["id"]: r.get("name") or r["id"] for r in json.loads(catalog_path.read_text(encoding="utf-8"))}
    existing = json.loads(events_path.read_text(encoding="utf-8")) if events_path.exists() else []
    ev = diff(old, new, names, day)
    events_path.write_text(json.dumps(merge(existing, ev), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(ev)} cambios nuevos")
    return 0
