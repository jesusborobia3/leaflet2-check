import shutil
from pathlib import Path

import pytest

from l2i import probe as P

FX = Path(__file__).parent / "fixtures" / "plugins"
HARNESS = (P.PROBE_DIR / "node_modules" / "leaflet").exists() and shutil.which("node")


def fixture_installer(name, version, prefix, env):
    nm = prefix / "node_modules"
    nm.mkdir(parents=True)
    shutil.copytree(FX / name, nm / name)
    (nm / "leaflet").symlink_to(P.PROBE_DIR / "node_modules" / "leaflet", target_is_directory=True)
    return None


def row(name, version="1.0.0"):
    return {"id": "cat/" + name, "npm": name, "npm_latest": version}


def test_clean_env_drops_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("GH_TOKEN", "x")
    env = P.clean_env(str(tmp_path))
    assert "GH_TOKEN" not in env and env["HOME"] == str(tmp_path)
    assert set(env) <= {"PATH", "HOME", "LANG", "npm_config_update_notifier", "npm_config_fund", "npm_config_audit"}


@pytest.mark.parametrize("esm,glob,level", [
    ({"status": "ok", "errors": []}, None, "loads"),
    ({"status": "ok", "errors": ["x"]}, None, "loads-with-errors"),
    ({"status": "fail", "error": "ReferenceError: L is not defined"}, {"status": "ok", "errors": []}, "global-only"),
    ({"status": "fail", "error": "a"}, {"status": "ok", "errors": ["warn"]}, "loads-with-errors"),
    ({"status": "fail", "error": "a"}, {"status": "fail", "error": "b"}, "fails"),
])
def test_classify(esm, glob, level):
    assert P.classify(esm, glob)["level"] == level


def test_classify_prefers_global_error():
    r = P.classify({"status": "fail", "error": "no L"}, {"status": "fail", "error": "extend is not a function"})
    assert r["detail"] == "extend is not a function"


def test_not_on_npm(tmp_path):
    r = P.probe_plugin({"id": "a/b", "npm": None, "npm_status": "no-publicado"}, tmp_path)
    assert r["level"] == "not-on-npm" and r["detail"] == "no-publicado"


def test_install_failed(tmp_path):
    r = P.probe_plugin(row("x"), tmp_path, installer=lambda *a: "npm install: E404")
    assert r["level"] == "install-failed"


def test_global_only_runs_second_probe(tmp_path):
    calls = []

    def runner(d, mode, env):
        calls.append(mode)
        return {"status": "fail", "error": "no L"} if mode == "esm" else {"status": "ok", "errors": []}

    r = P.probe_plugin(row("x"), tmp_path, runner=runner, installer=lambda n, v, p, e: None)
    assert calls == ["esm", "global"] and r["level"] == "global-only" and r["esm"] == "no L"


def test_probe_all_reuses_same_version_and_limit(tmp_path):
    rows = [row("a"), row("b", "2.0.0"), row("c")]
    done = {"cat/a": {"version": "1.0.0", "level": "loads"}, "cat/b": {"version": "1.0.0", "level": "fails"}}
    seen = []

    def runner(d, mode, env):
        seen.append(d.name)
        return {"status": "ok", "errors": []}

    out = P.probe_all(rows, tmp_path, done, limit=1, runner=runner,
                      installer=lambda n, v, p, e: None, log=lambda *_: None)
    assert seen == ["b"]                       # a se reutiliza, b cambió de versión, c queda por el límite
    assert out["cat/b"]["version"] == "2.0.0" and "cat/c" not in out


@pytest.mark.skipif(not HARNESS, reason="falta npm install en index/probe")
@pytest.mark.parametrize("name,level", [
    ("esm-ok", "loads"),
    ("umd-extend", "fails"),
    ("global-marker", "global-only"),
    ("noisy", "loads-with-errors"),
    ("default-import", "fails"),   # Leaflet 2 has no default export
    ("bad-main", "loads"),         # "type":"module" + CJS main: a bundler takes "module"
])
def test_real_harness(tmp_path, name, level):
    r = P.probe_plugin(row(name), tmp_path, installer=fixture_installer)
    assert r["level"] == level, r
    if name == "umd-extend":
        assert "extend is not a function" in r["detail"]
