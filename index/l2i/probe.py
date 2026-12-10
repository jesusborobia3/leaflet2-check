"""Instala cada plugin de npm y lo carga contra Leaflet 2 (ESM y global) con probe/probe.mjs.

Seguridad: se instala con --ignore-scripts y el proceso hijo corre con un entorno vacío
(sin tokens), un HOME temporal y un límite de tiempo.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .semver import newest_prerelease

PROBE_DIR = Path(__file__).resolve().parent.parent / "probe"
LEVELS = ("loads", "loads-with-errors", "global-only", "fails", "install-failed", "not-on-npm")


def clean_env(home: str) -> dict:
    """Entorno mínimo para npm y node: nada de tokens ni variables del usuario."""
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "LANG": "C.UTF-8",
            "npm_config_update_notifier": "false", "npm_config_fund": "false", "npm_config_audit": "false"}


def slug(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]", "_", name)


def install(name: str, version: str, prefix: Path, env: dict, timeout: int = 180) -> str | None:
    """Instala name@version en prefix. Devuelve None si fue bien o el error resumido."""
    prefix.mkdir(parents=True, exist_ok=True)
    cmd = ["npm", "install", "--prefix", str(prefix), f"{name}@{version}", "--ignore-scripts",
           "--legacy-peer-deps", "--omit=dev", "--no-package-lock", "--loglevel=error"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return "npm install: timeout"
    if r.returncode != 0:
        lines = [l for l in r.stderr.splitlines() if l.strip()]
        return "npm install: " + (" | ".join(lines[-2:]) if lines else f"exit {r.returncode}")[:300]
    # El plugin siempre ve Leaflet 2, aunque traiga su propio leaflet 1.x.
    nm_leaflet = prefix / "node_modules" / "leaflet"
    if nm_leaflet.is_symlink() or nm_leaflet.exists():
        shutil.rmtree(nm_leaflet) if nm_leaflet.is_dir() and not nm_leaflet.is_symlink() else nm_leaflet.unlink()
    nm_leaflet.symlink_to(PROBE_DIR / "node_modules" / "leaflet", target_is_directory=True)
    return None


def run_probe(plugin_dir: Path, mode: str, env: dict, timeout: int = 30) -> dict:
    cmd = ["node", "--max-old-space-size=512", str(PROBE_DIR / "probe.mjs"), str(plugin_dir), mode]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, cwd=PROBE_DIR)
    except subprocess.TimeoutExpired:
        return {"status": "fail", "mode": mode, "error": "timeout"}
    for line in reversed(r.stdout.splitlines()):
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                break
    tail = (r.stderr.strip().splitlines() or [f"exit {r.returncode}"])[-1]
    return {"status": "fail", "mode": mode, "error": ("crash: " + tail)[:300]}


def classify(esm: dict | None, glob: dict | None) -> dict:
    """Resume las dos pruebas en un nivel y el error que lo explica."""
    if esm and esm.get("status") == "ok":
        if esm.get("errors"):
            return {"level": "loads-with-errors", "detail": esm["errors"][0]}
        return {"level": "loads", "detail": None}
    if glob and glob.get("status") == "ok":
        if glob.get("errors"):
            return {"level": "loads-with-errors", "detail": "(global) " + glob["errors"][0]}
        return {"level": "global-only", "detail": (esm or {}).get("error")}
    err = (glob or {}).get("error") or (esm or {}).get("error")
    return {"level": "fails", "detail": err}


def _probe_version(name: str, version: str, work: Path, runner, installer) -> dict:
    """Instala name@version y lo carga en los dos modos. Devuelve nivel, detalle y error de cada modo."""
    with tempfile.TemporaryDirectory(dir=work) as home:
        env = clean_env(home)
        prefix = Path(home) / "p"
        err = installer(name, version, prefix, env)
        if err:
            return {"level": "install-failed", "detail": err}
        pdir = prefix / "node_modules" / name
        esm = runner(pdir, "esm", env)
        glob = None if esm.get("status") == "ok" and not esm.get("errors") else runner(pdir, "global", env)
    return {**classify(esm, glob), "esm": esm.get("error") or esm.get("status"),
            "global": None if glob is None else (glob.get("error") or glob.get("status"))}


def probe_plugin(row: dict, work: Path, runner=run_probe, installer=install) -> dict:
    """Prueba una fila de data/plugins.json: la versión `latest` y, si la hay, una previa más nueva."""
    base = {"id": row["id"], "npm": row.get("npm"), "version": row.get("npm_latest")}
    if not row.get("npm") or not row.get("npm_latest"):
        return {**base, "level": "not-on-npm", "detail": row.get("npm_status")}
    out = {**base, **_probe_version(row["npm"], row["npm_latest"], work, runner, installer)}
    nxt = newest_prerelease(row.get("npm_dist_tags"), row["npm_latest"])
    if nxt:
        r = _probe_version(row["npm"], nxt, work, runner, installer)
        out["next"] = {"version": nxt, "level": r["level"], "detail": r.get("detail")}
    return out


def best_level(result: dict) -> str:
    """El mejor nivel entre `latest` y la previa: lo que puede conseguir hoy quien migra."""
    levels = [result.get("level")] + ([result["next"]["level"]] if result.get("next") else [])
    return min(levels, key=lambda l: LEVELS.index(l) if l in LEVELS else len(LEVELS))


def probe_all(rows: list[dict], work: Path, done: dict | None = None, limit: int | None = None,
              runner=run_probe, installer=install, log=print, deadline: float | None = None,
              clock=None, on_progress=None) -> dict:
    """Prueba en serie (para no cargar la máquina) y reutiliza los resultados de la misma versión."""
    done = dict(done or {})
    work.mkdir(parents=True, exist_ok=True)
    n = 0
    for row in rows:
        prev = done.get(row["id"])
        nxt = newest_prerelease(row.get("npm_dist_tags"), row.get("npm_latest"))
        if (prev and prev.get("version") == row.get("npm_latest") and prev.get("level") != "install-failed"
                and (prev.get("next") or {}).get("version") == nxt):
            continue
        if limit is not None and n >= limit:
            break
        if deadline is not None and (clock or time.monotonic)() >= deadline:
            log("límite de tiempo: lo que falta queda para la próxima pasada")
            break
        done[row["id"]] = probe_plugin(row, work, runner, installer)
        n += 1
        log(f"{row['id']}: {done[row['id']]['level']}")
        if on_progress and n % 20 == 0:
            on_progress(done)
    return done
