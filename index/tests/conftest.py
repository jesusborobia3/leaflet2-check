import pytest


@pytest.fixture(autouse=True)
def _no_token(monkeypatch, tmp_path):
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setattr("l2i.npm.CACHE_DIR", str(tmp_path / "cache"))
