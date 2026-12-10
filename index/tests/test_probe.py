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


# --- Pieza 3: versión previa más nueva ---
from l2i import semver as S


@pytest.mark.parametrize("a,b,expected", [
    ("3.1.0", "3.0.19", True),
    ("2.0.0-alpha.1", "0.6.1", True),
    ("1.4.0-beta.0", "2.1.0", False),
    ("2.0.0", "2.0.0", False),
    ("2.0.0", "2.0.0-rc.1", True),
    ("2.0.0-beta.10", "2.0.0-beta.9", True),
    ("2.0.0-beta.1", "2.0.0-alpha.9", True),
    ("1.1.12-dev.1", "1.1.11", True),
    ("x", "1.0.0", False),
])
def test_semver_newer(a, b, expected):
    assert S.newer(a, b) is expected


def test_newest_prerelease():
    assert S.newest_prerelease({"old": "1.0.2", "beta": "3.1.0", "latest": "3.0.19"}, "3.0.19") == "3.1.0"
    assert S.newest_prerelease({"latest": "2.1.0", "next": "1.4.0-beta.0"}, "2.1.0") is None
    assert S.newest_prerelease({"latest": "2.0.0", "next": "2.0.0"}, "2.0.0") is None
    assert S.newest_prerelease({"latest": "1.0.0", "a": "2.0.0-alpha.1", "b": "2.0.0-beta.2"}, "1.0.0") == "2.0.0-beta.2"
    assert S.newest_prerelease(None, "1.0.0") is None


def test_probe_plugin_also_probes_newer_prerelease(tmp_path):
    seen = []

    def installer(name, version, prefix, env):
        seen.append(version)
        return None

    def runner(d, mode, env):
        ok = seen[-1] == "2.0.0-beta.1"
        return {"status": "ok", "errors": []} if ok else {"status": "fail", "error": "extend"}

    r = P.probe_plugin({"id": "c/x", "npm": "x", "npm_latest": "1.0.0",
                        "npm_dist_tags": {"latest": "1.0.0", "next": "2.0.0-beta.1"}},
                       tmp_path, runner=runner, installer=installer)
    assert seen == ["1.0.0", "2.0.0-beta.1"]
    assert r["level"] == "fails" and r["next"] == {"version": "2.0.0-beta.1", "level": "loads", "detail": None}
    assert P.best_level(r) == "loads"


def test_probe_all_reprobes_when_prerelease_changes(tmp_path):
    rowx = {"id": "c/x", "npm": "x", "npm_latest": "1.0.0", "npm_dist_tags": {"latest": "1.0.0", "next": "2.0.0-beta.2"}}
    done = {"c/x": {"id": "c/x", "version": "1.0.0", "level": "fails", "next": {"version": "2.0.0-beta.1", "level": "fails"}}}
    calls = []
    P.probe_all([rowx], tmp_path, done, runner=lambda d, m, e: {"status": "ok", "errors": []},
                installer=lambda n, v, p, e: calls.append(v), log=lambda *_: None)
    assert calls == ["1.0.0", "2.0.0-beta.2"]
    calls.clear()
    done2 = {"c/x": {"id": "c/x", "version": "1.0.0", "level": "fails", "next": {"version": "2.0.0-beta.2", "level": "fails"}}}
    P.probe_all([rowx], tmp_path, done2, installer=lambda n, v, p, e: calls.append(v), log=lambda *_: None)
    assert calls == []


def test_probe_all_stops_at_deadline(tmp_path):
    t = iter([0, 0, 100, 100])
    rows = [row("a"), row("b"), row("c")]
    res = P.probe_all(rows, tmp_path, runner=lambda d, m, e: {"status": "ok", "errors": []},
                      installer=lambda *a: None, log=lambda *_: None, deadline=50, clock=lambda: next(t))
    assert sorted(res) == ["cat/a", "cat/b"]
