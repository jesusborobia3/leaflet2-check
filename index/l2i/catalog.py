"""Lee la lista oficial de plugins de Leaflet (docs/_plugins/<categoría>/<plugin>.md)."""
from __future__ import annotations

import re
from pathlib import Path

FIELDS = ("name", "repo", "author", "author-url", "demo", "compatible-v2")
_FM = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.S)


def parse_plugin(text: str) -> dict:
    """Devuelve los campos del frontmatter y la descripción. Sin PyYAML: son pares clave: valor."""
    m = _FM.match(text.replace("\r\n", "\n"))
    if not m:
        raise ValueError("sin frontmatter")
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise ValueError(f"línea sin clave: {line!r}")
        meta[key.strip()] = value.strip().strip('"').strip("'")
    for req in ("name", "repo"):
        if not meta.get(req):
            raise ValueError(f"falta {req}")
    return {
        "name": meta["name"],
        "repo": meta["repo"].rstrip("/"),
        "author": meta.get("author", ""),
        "demo": meta.get("demo", ""),
        "declared_v2": meta.get("compatible-v2", "false").lower() == "true",
        "description": m.group(2).strip(),
    }


def slug(category: str, filename: str) -> str:
    return f"{category}/{Path(filename).stem}"


def load_catalog(plugins_dir: Path) -> list[dict]:
    out = []
    for path in sorted(plugins_dir.glob("*/*.md")):
        if path.name == "template.md":
            continue
        entry = parse_plugin(path.read_text(encoding="utf-8"))
        entry["id"] = slug(path.parent.name, path.name)
        entry["category"] = path.parent.name
        out.append(entry)
    return out


_GH = re.compile(r"^https?://(?:www\.)?github\.com/([^/]+)/([^/#?]+)", re.I)
_GL = re.compile(r"^https?://(?:www\.)?gitlab\.com/(.+?)(?:/-/.*)?$", re.I)


def repo_ref(url: str) -> dict | None:
    """Normaliza la URL del repo: {'host': 'github'|'gitlab', 'path': 'dueño/repo'}."""
    url = url.strip().split("#", 1)[0].split("?", 1)[0].rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    m = _GH.match(url)
    if m:
        return {"host": "github", "path": f"{m.group(1)}/{m.group(2)}".lower()}
    m = _GL.match(url)
    if m:
        return {"host": "gitlab", "path": m.group(1).lower()}
    return None
