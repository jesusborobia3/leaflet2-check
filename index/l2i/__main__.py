"""CLI:
  python -m l2i catalog <ruta a docs/_plugins> data/plugins.json
  python -m l2i probe data/plugins.json data/probe.json [--limit N]
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from .catalog import load_catalog
from .npm import resolve_all


def leaflet_version() -> str:
    from .probe import PROBE_DIR
    p = PROBE_DIR / "node_modules" / "leaflet" / "package.json"
    return json.loads(p.read_text())["version"]


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[0] == "catalog":
        plugins = load_catalog(Path(argv[1]))
        rows = resolve_all(plugins)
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
        results = probe_all(rows, Path(".cache/probe"), done, limit)
        out.write_text(json.dumps({"leaflet": ver, "results": dict(sorted(results.items()))},
                                  ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{len(results)} probados con leaflet {ver}: {dict(Counter(r['level'] for r in results.values()))}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
