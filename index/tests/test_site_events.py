import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

import pytest

from l2i import events, site

NOW = datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc)


def cat(pid, **kw):
    base = {"id": pid, "name": pid.split("/")[-1], "category": pid.split("/")[0], "repo": f"https://github.com/x/{pid.split('/')[-1]}",
            "description": "d", "npm": pid.split("/")[-1], "npm_status": "ok", "npm_latest": "1.0.0", "declared_v2": False}
    return {**base, **kw}


CATALOG = [
    cat("a/ok"),
    cat("a/claims", declared_v2=True),
    cat("b/nextfix"),
    cat("b/nopkg", npm=None, npm_latest=None, npm_status="sin-package-json"),
    cat("b/later"),
    cat("c/evil", name="<script>alert(1)</script>", description='"><img src=x onerror=alert(1)>', repo="javascript:alert(1)"),
]
PROBE = {"leaflet": "2.0.0-beta.6", "results": {
    "a/ok": {"id": "a/ok", "npm": "ok", "version": "1.0.0", "level": "loads"},
    "a/claims": {"id": "a/claims", "npm": "claims", "version": "1.0.0", "level": "fails", "detail": "TypeError: L.Control.extend is not a function"},
    "b/nextfix": {"id": "b/nextfix", "npm": "nextfix", "version": "1.0.0", "level": "fails", "detail": "x",
                  "next": {"version": "2.0.0-beta.1", "level": "loads", "detail": None}},
    "b/nopkg": {"id": "b/nopkg", "npm": None, "version": None, "level": "not-on-npm", "detail": "sin-package-json"},
    "c/evil": {"id": "c/evil", "npm": "evil", "version": "1.0.0", "level": "fails", "detail": "<b>boom</b>"},
}}


def by_id(rs):
    return {r["id"]: r for r in rs}


def test_rows_levels_and_mismatch():
    rs = by_id(site.rows(CATALOG, PROBE))
    assert rs["a/ok"]["level"] == "loads" and rs["a/ok"]["mismatch"]          # carga y el autor no lo declara
    assert rs["a/claims"]["mismatch"]                                         # lo declara y falla
    assert not rs["b/nextfix"]["mismatch"] or rs["b/nextfix"]["declared"] is False
    assert rs["b/later"]["level"] == "untested" and not rs["b/later"]["mismatch"]
    assert rs["b/nopkg"]["level"] == "not-on-npm" and not rs["b/nopkg"]["mismatch"]
    assert rs["b/nopkg"]["detail"] == "The repo has no package.json."


def test_mismatch_counts_prerelease_fix_as_loading():
    c = [cat("x/y", declared_v2=True)]
    p = {"results": {"x/y": {"level": "fails", "next": {"version": "2.0.0-alpha", "level": "loads"}}}}
    assert site.rows(c, p)[0]["mismatch"] is False


def test_summary():
    s = site.summary(site.rows(CATALOG, PROBE))
    assert s["total"] == 6
    assert s["levels"]["fails"] == 3 and s["levels"]["loads"] == 1 and s["levels"]["untested"] == 1
    assert s["declared_fail"] == 1 and s["undeclared_load"] == 2 and s["fixed_in_next"] == 1


class Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.scripts, self.hrefs, self.in_script = [], [], [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr" and "id" in a:
            self.ids.append(a["id"])
        if tag == "a":
            self.hrefs.append(a.get("href"))
        self.in_script = tag == "script"

    def handle_endtag(self, tag):
        self.in_script = False

    def handle_data(self, data):
        if self.in_script:
            self.scripts.append(data)


def test_render_escapes_third_party_text_and_keeps_anchors():
    html = site.render(site.rows(CATALOG, PROBE), PROBE, "2026-12-14 06:00 UTC")
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x" not in html and "<b>boom</b>" not in html
    p = Collect()
    p.feed(html)
    assert set(p.ids) == {c["id"] for c in CATALOG}
    assert "javascript:alert(1)" not in p.hrefs
    assert len(p.scripts) == 1 and "decodeURIComponent" in p.scripts[0]
    assert "2.0.0-beta.6" in html


def test_cli_anchor_matches_row_id():
    # La CLI enlaza a INDEX_URL#encodeURIComponent(id); el JS decodifica y busca el id literal.
    src = (Path(__file__).resolve().parents[2] / "src" / "deps.js").read_text()
    assert "https://jesusborobia3.github.io/leaflet2-check/" in src and "encodeURIComponent(r.id)" in src


@pytest.mark.skipif(not shutil.which("node"), reason="sin node")
def test_inline_js_is_valid(tmp_path):
    f = tmp_path / "x.js"
    f.write_text(site.JS)
    assert subprocess.run(["node", "--check", str(f)], capture_output=True).returncode == 0


def test_events_first_pass_is_silent():
    assert events.diff(None, PROBE) == []
    assert events.diff({"results": {}}, PROBE) == []


def test_events_change_and_prerelease_change():
    old = {"leaflet": "2.0.0-beta.5", "results": {
        "a/ok": {"level": "fails", "version": "0.9.0"},
        "a/claims": {"level": "fails"},
        "b/nextfix": {"level": "fails", "next": {"version": "2.0.0-alpha", "level": "fails"}},
        "c/evil": {"level": "fails"},
    }}
    ev = {e["id"]: e for e in events.diff(old, PROBE, {"a/ok": "OK plugin"}, "2026-12-14")}
    assert set(ev) == {"a/ok", "b/nextfix"}                     # b/nopkg es nuevo pero no está en npm
    assert ev["a/ok"]["from"] == "fails" and ev["a/ok"]["to"] == "loads" and ev["a/ok"]["name"] == "OK plugin"
    assert ev["b/nextfix"]["next_from"] == "fails" and ev["b/nextfix"]["next_to"] == "loads"
    assert ev["a/ok"]["leaflet_from"] == "2.0.0-beta.5"


def test_events_new_plugin_only_after_fill():
    old = {"results": {k: v for k, v in PROBE["results"].items() if k != "a/ok"}}
    ev = events.diff(old, PROBE, day="2026-12-14")
    assert [e["id"] for e in ev] == ["a/ok"] and ev[0]["kind"] == "new"
    tiny = {"results": {"c/evil": PROBE["results"]["c/evil"]}}
    assert events.diff(tiny, PROBE, day="2026-12-14") == []      # relleno de la primera pasada completa


def test_merge_dedup_and_cap():
    e = {"date": "2026-12-14", "id": "a"}
    assert events.merge([e], [e]) == [e]
    many = [{"date": "d", "id": str(i)} for i in range(events.MAX_EVENTS + 10)]
    assert len(events.merge([], many)) == events.MAX_EVENTS


def test_feed_is_valid_rss_and_escaped():
    evs = [{"date": "2026-12-14", "id": "c/evil", "name": "<x>&", "kind": "changed", "from": "fails", "to": "loads",
            "version": "1.0.0", "leaflet": "2.0.0", "leaflet_from": "2.0.0-beta.6", "next_from": None, "next_to": None}]
    xml = site.feed(evs, now=NOW)
    root = ET.fromstring(xml)
    items = root.findall("./channel/item")
    assert len(items) == 1
    assert items[0].findtext("title") == "<x>&: Fails → Loads"
    assert items[0].findtext("link").endswith("#c/evil")
    assert "Leaflet changed from 2.0.0-beta.6" in items[0].findtext("description")


def test_build_and_events_cli(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "plugins.json").write_text(json.dumps(CATALOG))
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"leaflet": "2.0.0-beta.6", "results": {k: {**v, "level": "fails"} for k, v in PROBE["results"].items()}}))
    (data / "probe.json").write_text(json.dumps(PROBE))
    assert events.run(old, data / "probe.json", data / "events.json", data / "plugins.json", "2026-12-14") == 0
    evs = json.loads((data / "events.json").read_text())
    assert [e["id"] for e in evs] == ["a/ok", "b/nopkg"] and evs[0]["name"] == "ok"
    s = site.build(data, tmp_path / "site", now=NOW)
    out = tmp_path / "site"
    assert {"index.html", "feed.xml", "probe.json", ".nojekyll"} <= {p.name for p in out.iterdir()}
    assert len(ET.fromstring((out / "feed.xml").read_text()).findall("./channel/item")) == 2
    assert s["total"] == 6


def test_endpoint_badges(tmp_path):
    catalog = [cat("group/" + level) for level in site.LEVELS]
    results = {c["id"]: {"level": c["name"]} for c in catalog if c["name"] != "untested"}
    results["group/fails"]["next"] = {"level": "loads"}
    (tmp_path / "plugins.json").write_text(json.dumps(catalog))
    (tmp_path / "probe.json").write_text(json.dumps({"results": results}))
    site.build(tmp_path, tmp_path / "out", now=NOW)
    colors = set()
    for level in site.LEVELS:
        badge = json.loads((tmp_path / "out/badge/group" / f"{level}.json").read_text())
        assert badge == {"schemaVersion": 1, "label": "Leaflet 2", "message": level, "color": badge["color"]}
        colors.add(badge["color"])
    assert len(colors) == len(site.LEVELS)


def test_badge_stays_in_output_directory(tmp_path):
    (tmp_path / "plugins.json").write_text(json.dumps([cat("../../outside")]))
    with pytest.raises(ValueError, match="Invalid badge id"):
        site.build(tmp_path, tmp_path / "out", now=NOW)
    assert not (tmp_path / "outside.json").exists()
