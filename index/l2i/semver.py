"""Comparación de versiones semver (con prerelease) sin dependencias."""
from __future__ import annotations

import re

_V = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+.*)?$")


def parse(v: str):
    m = _V.match(str(v or "").strip())
    if not m:
        return None
    pre = m.group(4)
    ids = tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in pre.split(".")) if pre else None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))), ids


def key(v: str):
    """Clave de orden: una prerelease va antes que su versión final."""
    p = parse(v)
    if p is None:
        return None
    core, ids = p
    return (core, 0, ids) if ids else (core, 1, ())


def newer(a: str, b: str) -> bool:
    ka, kb = key(a), key(b)
    return ka is not None and kb is not None and ka > kb


def newest_prerelease(dist_tags: dict | None, latest: str | None) -> str | None:
    """La versión de una etiqueta distinta de `latest` que sea más nueva que `latest` (p. ej. beta 3.1.0)."""
    if not dist_tags or not latest or key(latest) is None:
        return None
    best = None
    for tag, ver in dist_tags.items():
        if tag == "latest" or key(ver) is None or not newer(ver, latest):
            continue
        if best is None or newer(ver, best):
            best = ver
    return best
