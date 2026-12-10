"""CLI:
  python -m l2i catalog <ruta a docs/_plugins> data/plugins.json
  python -m l2i leaflet-target          (la versión 2.x más nueva publicada en npm)
  python -m l2i probe data/plugins.json data/probe.json [--limit N] [--max-minutes M]
  python -m l2i events <probe anterior> data/probe.json data/events.json [--date AAAA-MM-DD]
  python -m l2i site data ../site [--base-url URL]
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

from .catalog import load_catalog
from .npm import resolve_all


def leaflet_version() -> str:
    from .probe import PROBE_DIR
    p = PROBE_DIR / "node_modules" / "leaflet" / "package.json"
    return json.loads(p.read_text())["version"]


def keep_previous_on_net_error(rows: list[dict], prev: list[dict]) -> list[dict]:
    """Si npm o GitHub fallan para un plugin, se queda la resolución de la semana anterior."""
    by_id = {r["id"]: r for r in prev}
    out = []
    for r in rows:
        p = by_id.get(r["id"])
        if r.get("npm_status") == "error-red" and p and p.get("npm_status") != "error-red":
            r = {**r, **{k: v for k, v in p.items() if k.startswith("npm") or k in ("leaflet_range", "deprecated", "pkg_name")}}
        out.append(r)
    return out


def leaflet_target(dist_tags: dict) -> str | None:
    """La versión 2.x más nueva entre las etiquetas de npm de leaflet (beta hoy, latest cuando salga la 2.0)."""
    from .semver import key, newer
    best = None
    for v in dist_tags.values():
        k = key(v)
        if k and k[0][0] == 2 and (best is None or newer(v, best)):
            best = v
    return best


def main(argv: list[str]) -> int:
    if argv[:1] == ["leaflet-target"]:
        from .npm import http_json
        v = leaflet_target((http_json("https://registry.npmjs.org/leaflet", use_cache=False) or {}).get("dist-tags") or {})
        if not v:
            print("no hay ninguna versión 2.x de leaflet en npm", file=sys.stderr)
            return 1
        print(v)
        return 0
    if len(argv) >= 3 and argv[0] == "catalog":
        plugins = load_catalog(Path(argv[1]))
        rows = resolve_all(plugins)
        old = Path(argv[2])
        if old.exists():
            rows = keep_previous_on_net_error(rows, json.loads(old.read_text(encoding="utf-8")))
        Path(argv[2]).parent.mkdir(parents=True, exist_ok=True)
        Path(argv[2]).write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        c = Counter(r["npm_status"] for r in rows)
        print(f"{len(rows)} plugins; declarados v2: {sum(r['declared_v2'] for r in rows)}; npm: {dict(c)}")
        return 0
    if len(argv) >= 3 and argv[0] == "probe":
        from .probe import probe_all
        limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
        rows = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        out = Path(argv[2])
        ver = leaflet_version()
        prev = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
        done = prev.get("results", {}) if prev.get("leaflet") == ver else {}
        mins = float(argv[argv.index("--max-minutes") + 1]) if "--max-minutes" in argv else None
        deadline = time.monotonic() + mins * 60 if mins else None
        ids = {r["id"] for r in rows}

        def save(res):
            res = {k: v for k, v in res.items() if k in ids}  # fuera los plugins que ya no están en la lista
            out.write_text(json.dumps({"leaflet": ver, "results": dict(sorted(res.items()))},
                                      ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            return res

        results = save(probe_all(rows, Path(".cache/probe"), done, limit, deadline=deadline, on_progress=save))
        print(f"{len(results)} probados con leaflet {ver}: {dict(Counter(r['level'] for r in results.values()))}")
        return 0
    if len(argv) >= 4 and argv[0] == "events":
        from .events import run
        day = argv[argv.index("--date") + 1] if "--date" in argv else None
        return run(Path(argv[1]), Path(argv[2]), Path(argv[3]), Path(argv[2]).parent / "plugins.json", day)
    if len(argv) >= 3 and argv[0] == "site":
        from .site import BASE_URL, build
        base = argv[argv.index("--base-url") + 1] if "--base-url" in argv else BASE_URL
        s = build(Path(argv[1]), Path(argv[2]), base)
        print(f"web: {s['total']} plugins, {s['levels']}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
