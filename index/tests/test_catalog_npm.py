from pathlib import Path

import pytest

from l2i.catalog import load_catalog, parse_plugin, repo_ref
from l2i.npm import NetError, leaflet_range, repo_of_package, resolve, resolve_all

MD = """---
name: Leaflet.heat
repo: https://github.com/Leaflet/Leaflet.heat/
author: Volodymyr Agafonkin
author-url: https://github.com/mourner
demo: https://leaflet.github.io/Leaflet.heat/demo/
compatible-v2: true
---

A tiny heatmap plugin.
"""


def test_parse_plugin():
    p = parse_plugin(MD)
    assert p["name"] == "Leaflet.heat"
    assert p["repo"] == "https://github.com/Leaflet/Leaflet.heat"
    assert p["declared_v2"] is True
    assert p["description"] == "A tiny heatmap plugin."


def test_parse_plugin_crlf_and_default_false():
    p = parse_plugin(MD.replace("compatible-v2: true\n", "").replace("\n", "\r\n"))
    assert p["declared_v2"] is False


@pytest.mark.parametrize("bad", ["no frontmatter", "---\nname: x\n---\n", "---\nrepo: y\n---\n"])
def test_parse_plugin_rejects(bad):
    with pytest.raises(ValueError):
        parse_plugin(bad)


def test_load_catalog_skips_template(tmp_path: Path):
    (tmp_path / "heatmaps").mkdir()
    (tmp_path / "heatmaps" / "leaflet-heat.md").write_text(MD, encoding="utf-8")
    (tmp_path / "template.md").write_text("---\nname: required\nrepo: required\n---\n", encoding="utf-8")
    rows = load_catalog(tmp_path)
    assert [r["id"] for r in rows] == ["heatmaps/leaflet-heat"]
    assert rows[0]["category"] == "heatmaps"


@pytest.mark.parametrize("url,expected", [
    ("https://github.com/Leaflet/Leaflet.heat", {"host": "github", "path": "leaflet/leaflet.heat"}),
    ("https://github.com/a/b.git", {"host": "github", "path": "a/b"}),
    ("https://github.com/a/b/tree/main/pkg", {"host": "github", "path": "a/b"}),
    ("https://gitlab.com/grp/sub/proj/-/tree/main", {"host": "gitlab", "path": "grp/sub/proj"}),
    ("https://gitlab.com/IvanSanchez/Leaflet.GLMarkers#readme", {"host": "gitlab", "path": "ivansanchez/leaflet.glmarkers"}),
    ("https://wordpress.org/plugins/x/", None),
])
def test_repo_ref(url, expected):
    assert repo_ref(url) == expected


@pytest.mark.parametrize("doc", [
    {"repository": {"type": "git", "url": "git+https://github.com/Leaflet/Leaflet.heat.git"}},
    {"repository": "git://github.com/Leaflet/Leaflet.heat.git"},
    {"repository": "git@github.com:Leaflet/Leaflet.heat.git"},
    {"repository": "github:Leaflet/Leaflet.heat"},
    {"repository": "Leaflet/Leaflet.heat"},
    {"homepage": "https://github.com/Leaflet/Leaflet.heat#readme"},
])
def test_repo_of_package(doc):
    assert repo_of_package(doc) == {"host": "github", "path": "leaflet/leaflet.heat"}


def test_leaflet_range_prefers_peer():
    assert leaflet_range({"peerDependencies": {"leaflet": "^1.9 || ^2.0.0-beta"},
                          "devDependencies": {"leaflet": "^1.9.4"}}) == "peerDependencies:^1.9 || ^2.0.0-beta"
    assert leaflet_range({}) is None


def fake_fetch(table):
    return lambda url: table.get(url)


PLUGIN = {"name": "Leaflet.heat", "repo": "https://github.com/Leaflet/Leaflet.heat"}
RAW = "https://raw.githubusercontent.com/leaflet/leaflet.heat/HEAD/package.json"
REG = "https://registry.npmjs.org/leaflet.heat"


def test_resolve_ok():
    reg = {"dist-tags": {"latest": "1.0.1"}, "time": {"1.0.1": "2026-11-20T10:00:00Z"},
           "versions": {"1.0.1": {"repository": "github:Leaflet/Leaflet.heat",
                                  "peerDependencies": {"leaflet": "^1.9.0 || ^2.0.0-0"}}}}
    r = resolve(PLUGIN, fake_fetch({RAW: {"name": "leaflet.heat"}, REG: reg}))
    assert r["npm"] == "leaflet.heat" and r["npm_status"] == "ok"
    assert r["npm_published"] == "2026-11-20"
    assert r["leaflet_range"].startswith("peerDependencies:")


def test_resolve_rejects_name_squatted_by_other_repo():
    reg = {"dist-tags": {"latest": "0.1.0"}, "versions": {"0.1.0": {"repository": "github:someone/else"}}}
    r = resolve(PLUGIN, fake_fetch({RAW: {"name": "leaflet.heat"}, REG: reg}))
    assert r["npm"] is None and r["npm_status"] == "otro-repo"


def test_resolve_not_published_and_no_package_json():
    assert resolve(PLUGIN, fake_fetch({RAW: {"name": "x"}}))["npm_status"] == "no-publicado"
    assert resolve(PLUGIN, fake_fetch({}))["npm_status"] == "sin-package-json"
    assert resolve({"name": "w", "repo": "https://wordpress.org/plugins/w"}, fake_fetch({}))["npm_status"] == "repo-no-git"


def test_resolve_accepts_transferred_repo():
    reg = {"dist-tags": {"latest": "1.0.0"}, "versions": {"1.0.0": {"repository": "github:oldowner/Leaflet.heat"}}}
    r = resolve(PLUGIN, fake_fetch({RAW: {"name": "leaflet.heat"}, REG: reg}))
    assert r["npm"] == "leaflet.heat" and r["npm_status"] == "ok-repo-movido"


def test_resolve_accepts_renamed_repo_same_owner_but_not_fork():
    ok = {"dist-tags": {"latest": "1.0.0"}, "versions": {"1.0.0": {"repository": "github:Leaflet/heat-old-name"}}}
    assert resolve(PLUGIN, fake_fetch({RAW: {"name": "leaflet.heat"}, REG: ok}))["npm_status"] == "ok-repo-movido"
    fork = {"dist-tags": {"latest": "1.0.0"}, "versions": {"1.0.0": {"repository": "github:someone/other-heat"}}}
    assert resolve(PLUGIN, fake_fetch({RAW: {"name": "leaflet.heat"}, REG: fork}))["npm_status"] == "otro-repo"


def test_resolve_all_marks_network_errors_without_crashing():
    def boom(url):
        raise NetError("429")
    rows = resolve_all([PLUGIN], fetch=boom, workers=1)
    assert rows[0]["npm_status"] == "error-red" and rows[0]["npm"] is None


from l2i.__main__ import keep_previous_on_net_error, leaflet_target


def test_keep_previous_on_net_error():
    prev = [{"id": "a", "npm": "x", "npm_status": "ok", "npm_latest": "1.0.0", "leaflet_range": "peer:^1"}]
    rows = [{"id": "a", "npm": None, "npm_status": "error-red", "error": "429"},
            {"id": "b", "npm": None, "npm_status": "error-red"}]
    out = keep_previous_on_net_error(rows, prev)
    assert out[0]["npm"] == "x" and out[0]["npm_latest"] == "1.0.0" and out[0]["npm_status"] == "ok"
    assert out[1]["npm_status"] == "error-red"


def test_leaflet_target():
    assert leaflet_target({"latest": "1.9.4", "alpha": "2.0.0-alpha.1", "beta": "2.0.0-beta.6"}) == "2.0.0-beta.6"
    assert leaflet_target({"latest": "2.0.0", "beta": "2.0.0-beta.6"}) == "2.0.0"
    assert leaflet_target({"latest": "1.9.4"}) is None
