"""Resuelve cada plugin a su paquete de npm, comprobando que el paquete apunta al mismo repo."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .catalog import repo_ref

UA = "leaflet2-check-index (+https://github.com/jesusborobia3/leaflet2-check)"
CACHE_DIR = os.environ.get("L2I_CACHE", ".cache/http")


class NetError(Exception):
    """La fuente no respondió (límite, 5xx o red) tras varios intentos."""


def _cache_path(url: str) -> str:
    return os.path.join(CACHE_DIR, hashlib.sha256(url.encode()).hexdigest() + ".json")


def _headers(url: str) -> dict:
    h = {"User-Agent": UA, "Accept": "application/json"}
    if url.startswith("https://api.github.com/") and os.environ.get("GH_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
        h["Accept"] = "application/vnd.github.raw+json"
    return h


def http_json(url: str, timeout: int = 20, use_cache: bool = True, tries: int = 3):
    """GET JSON. 404 → None. Cachea respuestas buenas y 404. Límite (403/429) o red → NetError."""
    cp = _cache_path(url)
    if use_cache and os.path.exists(cp):
        with open(cp, encoding="utf-8") as f:
            return json.load(f)["body"]
    req = urllib.request.Request(url, headers=_headers(url))
    last: Exception | None = None
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", "replace")
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                body = None
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                body = None
                break
            last = e
            if e.code in (403, 429):
                raise NetError(f"{url}: HTTP {e.code}") from e  # no machacar una fuente que limita
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
        time.sleep(2 * (attempt + 1))
    else:
        raise NetError(f"{url}: {last}")
    if use_cache:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(cp, "w", encoding="utf-8") as f:
            json.dump({"url": url, "body": body}, f)
    return body


def package_json_urls(ref: dict) -> list[str]:
    if ref["host"] == "github":
        # Con token, la API (5.000/h); sin token, raw.githubusercontent (límite más estricto).
        if os.environ.get("GH_TOKEN"):
            return [f"https://api.github.com/repos/{ref['path']}/contents/package.json"]
        return [f"https://raw.githubusercontent.com/{ref['path']}/HEAD/package.json"]
    if ref["host"] == "gitlab":
        return [f"https://gitlab.com/{ref['path']}/-/raw/HEAD/package.json"]
    return []


def repo_of_package(doc: dict) -> dict | None:
    """Saca la referencia de repo del campo `repository` (o `homepage`) de un package.json o del registro."""
    rep = doc.get("repository")
    url = rep.get("url") if isinstance(rep, dict) else rep
    for c in (url, doc.get("homepage")):
        if not isinstance(c, str) or not c:
            continue
        c = re.sub(r"^git\+", "", c)
        c = re.sub(r"^git://", "https://", c)
        c = re.sub(r"^git@github\.com:", "https://github.com/", c)
        c = re.sub(r"^github:", "https://github.com/", c)
        if re.match(r"^[\w.-]+/[\w.-]+$", c):
            c = "https://github.com/" + c
        ref = repo_ref(c)
        if ref:
            return ref
    return None


def leaflet_range(doc: dict) -> str | None:
    for field in ("peerDependencies", "dependencies", "devDependencies"):
        rng = (doc.get(field) or {}).get("leaflet")
        if rng:
            return f"{field}:{rng}"
    return None


def _moved(reg_ref: dict, ref: dict) -> bool:
    """Mismo repo con otro dueño (traspaso) o mismo dueño con otro nombre (renombrado)."""
    a, b = reg_ref["path"].split("/"), ref["path"].split("/")
    return reg_ref["host"] == ref["host"] and (a[-1] == b[-1] or a[0] == b[0])


def resolve(plugin: dict, fetch=http_json) -> dict:
    """Devuelve {'npm': nombre|None, 'npm_status': motivo, ...}."""
    ref = repo_ref(plugin["repo"])
    if not ref:
        return {"npm": None, "npm_status": "repo-no-git"}
    pkg = None
    for url in package_json_urls(ref):
        pkg = fetch(url)
        if pkg:
            break
    if not isinstance(pkg, dict) or not pkg.get("name"):
        return {"npm": None, "npm_status": "sin-package-json"}
    name = pkg["name"]
    reg = fetch("https://registry.npmjs.org/" + urllib.parse.quote(name, safe="@"))
    if not isinstance(reg, dict) or "versions" not in reg:
        return {"npm": None, "npm_status": "no-publicado", "pkg_name": name}
    latest = (reg.get("dist-tags") or {}).get("latest")
    meta = (reg.get("versions") or {}).get(latest, {})
    reg_ref = repo_of_package(meta) or repo_of_package(reg)
    moved = bool(reg_ref and reg_ref != ref and _moved(reg_ref, ref))
    if reg_ref and reg_ref != ref and not moved:
        return {"npm": None, "npm_status": "otro-repo", "pkg_name": name,
                "npm_repo": f"{reg_ref['host']}:{reg_ref['path']}"}
    times = reg.get("time") or {}
    return {
        "npm": name,
        "npm_status": ("ok-repo-movido" if moved else "ok") if reg_ref else "ok-sin-repo",
        "npm_latest": latest,
        "npm_published": (times.get(latest) or "")[:10] or None,
        "npm_dist_tags": reg.get("dist-tags") or {},
        "leaflet_range": leaflet_range(meta),
        "deprecated": bool(meta.get("deprecated")),
    }


def resolve_all(plugins: list[dict], fetch=http_json, workers: int = 4) -> list[dict]:
    def one(p):
        out = dict(p)
        try:
            out.update(resolve(p, fetch))
        except NetError as e:
            out.update({"npm": None, "npm_status": "error-red", "error": str(e)[:200]})
        return out

    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(one, plugins))
