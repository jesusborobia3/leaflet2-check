"""Web estática del índice: una tabla de los plugins y un RSS de cambios.

  python -m l2i site data/ ../site [--base-url URL]

Todo el texto que viene de terceros (descripciones, errores, nombres) se escapa.
La tabla se genera en el HTML (las anclas #<id> funcionan sin JS); el JS solo filtra.
"""
from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import datetime, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path

BASE_URL = "https://jesusborobia3.github.io/leaflet2-check/"
REPO_URL = "https://github.com/jesusborobia3/leaflet2-check"

LEVELS = {
    "loads": ("Loads", "Bundled with esbuild and executed in jsdom against Leaflet 2 without errors, as an ES module import."),
    "loads-with-errors": ("Loads, logs errors", "Executes, but logs errors to the console while loading."),
    "global-only": ("Only with global L", "Only loads if a global window.L is set first; Leaflet 2 no longer creates it."),
    "fails": ("Fails", "Throws while loading against Leaflet 2."),
    "install-failed": ("Install failed", "npm could not install the package."),
    "not-on-npm": ("Not on npm", "No npm package found for this plugin, so it was not tested."),
    "untested": ("Not tested yet", "In the official list but not tested yet."),
}
ORDER = list(LEVELS)
BADGE_COLORS = {
    "loads": "green", "loads-with-errors": "yellow", "global-only": "orange",
    "fails": "red", "install-failed": "blueviolet", "not-on-npm": "lightgrey", "untested": "blue",
}

# npm_status de data/plugins.json (en español en el catálogo) → texto de la web
NPM_STATUS = {
    "sin-package-json": "The repo has no package.json.",
    "no-publicado": "The package.json names a package that is not on npm.",
    "repo-no-git": "The plugin's link is not a Git repository.",
    "otro-repo": "The npm package with that name belongs to another repo.",
    "error-red": "npm or GitHub did not answer when the list was resolved.",
}


def _e(s) -> str:
    return escape("" if s is None else str(s), quote=True)


def rows(catalog: list[dict], probe: dict) -> list[dict]:
    res = (probe or {}).get("results") or {}
    out = []
    for c in catalog:
        r = res.get(c["id"]) or {}
        level = r.get("level") or ("not-on-npm" if not c.get("npm") or not c.get("npm_latest") else "untested")
        nxt = r.get("next") or None
        declared = bool(c.get("declared_v2"))
        ok = level == "loads" or (nxt or {}).get("level") == "loads"
        tested = level not in ("untested", "not-on-npm", "install-failed")
        out.append({
            "id": c["id"],
            "name": c.get("name") or c["id"],
            "category": c.get("category") or "",
            "repo": c.get("repo") or "",
            "description": c.get("description") or "",
            "npm": r.get("npm") or c.get("npm") or "",
            "version": r.get("version") or c.get("npm_latest") or "",
            "published": c.get("npm_published") or "",
            "deprecated": bool(c.get("deprecated")),
            "declared": declared,
            "level": level,
            "detail": (NPM_STATUS.get(r.get("detail") or c.get("npm_status"), "") if level == "not-on-npm"
                       else r.get("detail") or ""),
            "next": nxt,
            # el autor dice que funciona y la prueba dice que no (o al revés)
            "mismatch": tested and declared != ok,
        })
    return out


def summary(rs: list[dict]) -> dict:
    c = Counter(r["level"] for r in rs)
    return {
        "total": len(rs),
        "levels": {k: c.get(k, 0) for k in ORDER},
        "declared": sum(r["declared"] for r in rs),
        "declared_fail": sum(r["declared"] and r["mismatch"] for r in rs),
        "undeclared_load": sum((not r["declared"]) and r["mismatch"] for r in rs),
        "fixed_in_next": sum(r["level"] != "loads" and (r["next"] or {}).get("level") == "loads" for r in rs),
    }


def _safe_url(u: str) -> str:
    return u if u.startswith(("https://", "http://")) else ""


def _row_html(r: dict) -> str:
    label = LEVELS.get(r["level"], (r["level"], ""))[0]
    name = _e(r["name"])
    repo = _safe_url(r["repo"])
    name_html = f'<a href="{_e(repo)}" rel="nofollow noopener">{name}</a>' if repo else name
    npm = ""
    if r["npm"]:
        npm = (f'<a href="https://www.npmjs.com/package/{_e(r["npm"])}" rel="nofollow noopener"><code>{_e(r["npm"])}</code></a>'
               f' <span class="v">{_e(r["version"])}</span>')
        if r["deprecated"]:
            npm += ' <span class="tag">deprecated</span>'
    nxt = ""
    if r["next"]:
        n = r["next"]
        nxt = (f'<div class="next">prerelease <code>{_e(n.get("version"))}</code>: '
               f'<span class="lv lv-{_e(n.get("level"))}">{_e(LEVELS.get(n.get("level"), (n.get("level"),))[0])}</span></div>')
    declared = '<span class="yes">yes</span>' if r["declared"] else '<span class="no">no</span>'
    if r["mismatch"]:
        declared += ' <span class="tag warn" title="The author\'s claim and the load test disagree">≠ test</span>'
    detail = f'<code class="err">{_e(r["detail"][:300])}</code>' if r["detail"] else ""
    return (
        f'<tr id="{_e(r["id"])}" data-level="{_e(r["level"])}" data-cat="{_e(r["category"])}" '
        f'data-mismatch="{int(r["mismatch"])}" data-declared="{int(r["declared"])}" '
        f'data-next="{_e((r["next"] or {}).get("level", ""))}" '
        f'data-q="{_e((r["name"] + " " + r["npm"] + " " + r["description"]).lower())}">'
        f'<td>{name_html}<a class="anchor" href="#{_e(r["id"])}" aria-label="Link to this row">#</a>'
        f'<div class="desc">{_e(r["description"][:160])}</div></td>'
        f'<td>{_e(r["category"])}</td><td>{npm}</td><td>{declared}</td>'
        f'<td><span class="lv lv-{_e(r["level"])}">{_e(label)}</span>{nxt}</td><td>{detail}</td></tr>'
    )


CSS = """
body{font:15px/1.45 system-ui,sans-serif;margin:0 auto;max-width:1200px;padding:1rem;color:#1d1d1f}
h1{margin:.2rem 0}.lede{max-width:52rem}code{font-size:.85em}
.cards{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0}.card{border:1px solid #ddd;border-radius:6px;padding:.4rem .7rem}
.card b{font-size:1.3em;display:block}
.filters{display:flex;flex-wrap:wrap;gap:.6rem;align-items:center;margin:1rem 0;position:sticky;top:0;background:#fff;padding:.4rem 0}
table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #eee;padding:.35rem;text-align:left;vertical-align:top}
th{background:#f6f6f6}.desc{color:#666;font-size:.85em}.v{color:#666;font-size:.85em}
.lv{border-radius:4px;padding:0 .35rem;white-space:nowrap}.lv-loads{background:#d7f5dd}.lv-fails{background:#fbd9d9}
.lv-loads-with-errors,.lv-global-only{background:#fff1c7}.lv-install-failed,.lv-not-on-npm,.lv-untested{background:#eee}
.tag{font-size:.75em;border:1px solid #999;border-radius:3px;padding:0 .25rem}.warn{border-color:#c60;color:#c60}
.err{color:#900;word-break:break-word}.next{font-size:.85em;margin-top:.2rem}.yes{color:#070}.no{color:#666}
.anchor{margin-left:.3rem;color:#bbb;text-decoration:none}tr:target,tr.hl{background:#fffbe0}
/* phones: one card per row instead of a table wider than the screen */
@media (max-width:700px){thead{display:none}table,tbody,tr,td{display:block}tr[hidden]{display:none}tr{border-bottom:1px solid #8886;padding:.6em 0}td,td.n,td.num{border:0;padding:.1em 0;text-align:left;overflow-wrap:anywhere}td:empty{display:none}td:nth-child(3):not(:empty)::before{content:"npm: ";font-size:85%;opacity:.7}td:nth-child(4):not(:empty)::before{content:"Declares v2: ";font-size:85%;opacity:.7}td:nth-child(5):not(:empty)::before{content:"Load test: ";font-size:85%;opacity:.7}td:nth-child(2){display:none}}
"""

JS = """
const $=s=>document.querySelector(s);const rows=[...document.querySelectorAll('tbody tr')];
function apply(){const lv=$('#f-level').value,cat=$('#f-cat').value,mm=$('#f-mm').checked,q=$('#f-q').value.trim().toLowerCase();let n=0;
for(const r of rows){const d=r.dataset;const ok=(!lv||d.level===lv||(lv==='fixed-in-next'&&d.next==='loads'&&d.level!=='loads'))&&(!cat||d.cat===cat)&&(!mm||d.mismatch==='1')&&(!q||d.q.includes(q));r.hidden=!ok;if(ok)n++;}
$('#count').textContent=n+' shown';}
for(const id of ['#f-level','#f-cat','#f-mm','#f-q'])$(id).addEventListener('input',apply);
function jump(){if(!location.hash)return;let id;try{id=decodeURIComponent(location.hash.slice(1));}catch(e){return;}
const el=document.getElementById(id);if(el){el.hidden=false;el.classList.add('hl');el.scrollIntoView({block:'center'});}}
window.addEventListener('hashchange',jump);apply();jump();
"""


def render(rs: list[dict], probe: dict, generated: str) -> str:
    s = summary(rs)
    leaflet = _e((probe or {}).get("leaflet") or "?")
    cats = sorted({r["category"] for r in rs if r["category"]})
    lv_opts = "".join(f'<option value="{k}">{_e(v[0])} ({s["levels"][k]})</option>' for k, v in LEVELS.items() if s["levels"][k])
    cat_opts = "".join(f'<option value="{_e(c)}">{_e(c)}</option>' for c in cats)
    cards = "".join(f'<div class="card" title="{_e(LEVELS[k][1])}"><b>{s["levels"][k]}</b>{_e(LEVELS[k][0])}</div>'
                    for k in ORDER if s["levels"][k])
    body = "\n".join(_row_html(r) for r in sorted(rs, key=lambda r: (ORDER.index(r["level"]) if r["level"] in ORDER else 99, r["name"].lower())))
    legend = "".join(f"<li><b>{_e(v[0])}</b>: {_e(v[1])}</li>" for v in LEVELS.values())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Leaflet 2 plugin load test: which plugins actually load on Leaflet {leaflet}</title>
<meta name="description" content="Every plugin in Leaflet's official list, installed from npm, bundled and loaded against Leaflet {leaflet}. What the author declares next to what the test shows.">
<link rel="alternate" type="application/rss+xml" title="Leaflet 2 plugin status changes" href="feed.xml">
<style>{CSS}</style></head><body>
<h1>Which Leaflet plugins load on Leaflet 2?</h1>
<p class="lede">Every plugin in <a href="https://leafletjs.com/plugins.html">Leaflet's official list</a>, installed from npm,
bundled with esbuild the way an app would and executed in jsdom against <b>Leaflet {leaflet}</b>, without a global <code>L</code> and with one.
The newest prerelease is tested too when it is newer than <code>latest</code>.
“Declares v2” is the <code>compatible-v2</code> flag the author sets in the list; nobody checks it, so this page does.</p>
<p class="lede"><b>“Loads” only means the file runs without throwing.</b> It is not a functional test.
Updated every Monday · Generated {_e(generated)} · <a href="feed.xml">RSS of status changes</a> · <a href="probe.json">probe.json</a> ·
<a href="{REPO_URL}">CLI and GitHub Action</a> that flag these plugins in your <code>package.json</code>.</p>
<div class="cards"><div class="card"><b>{s["total"]}</b>plugins in the list</div>{cards}
<div class="card" title="Declares v2 in the official list but the test disagrees"><b>{s["declared_fail"]}</b>declare v2, test disagrees</div>
<div class="card"><b>{s["fixed_in_next"]}</b>fixed in a prerelease</div></div>
<div class="filters"><select id="f-level" aria-label="Load test result"><option value="">All results</option>{lv_opts}<option value="fixed-in-next">Fixed in a prerelease</option></select>
<select id="f-cat" aria-label="Category"><option value="">All categories</option>{cat_opts}</select>
<label><input type="checkbox" id="f-mm"> Author's claim ≠ test</label>
<input id="f-q" type="search" aria-label="Search name or npm package" placeholder="Search name or npm package"> <span id="count"></span></div>
<table><thead><tr><th>Plugin</th><th>Category</th><th>npm</th><th>Declares v2</th><th>Load test</th><th>Error</th></tr></thead>
<tbody>
{body}
</tbody></table>
<h2>What the results mean</h2><ul>{legend}</ul>
<p>Plugin code is installed with <code>--ignore-scripts</code> and run in a throwaway environment with no credentials.
Nothing here is sent to the plugins' repositories: if your plugin is listed wrongly, <a href="{REPO_URL}/issues">open an issue here</a>.</p>
<script>{JS}</script><script data-goatcounter="https://jesusbs14.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body></html>
"""


def _level_name(lv) -> str:
    return LEVELS.get(lv, (lv or "none",))[0] if lv else "none"


def feed(events: list[dict], base_url: str = BASE_URL, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    items = []
    for ev in events[:100]:
        d = datetime.fromisoformat(ev["date"]).replace(tzinfo=timezone.utc)
        if ev.get("kind") == "new":
            title = f'{ev["name"]}: {_level_name(ev["to"])} on Leaflet {ev.get("leaflet")}'
        else:
            title = f'{ev["name"]}: {_level_name(ev["from"])} → {_level_name(ev["to"])}'
        desc = f'{ev.get("version") or ""} on Leaflet {ev.get("leaflet")}.'
        if ev.get("next_to") or ev.get("next_from"):
            desc += f' Prerelease {ev.get("next_version") or ""}: {_level_name(ev.get("next_from"))} → {_level_name(ev.get("next_to"))}.'
        if ev.get("leaflet_from") and ev.get("leaflet_from") != ev.get("leaflet"):
            desc += f' (Leaflet changed from {ev["leaflet_from"]}.)'
        link = f'{base_url}#{ev["id"]}'
        guid = f'{ev["id"]}@{ev["date"]}:{ev.get("from")}>{ev.get("to")}:{ev.get("next_to")}'
        items.append(f"<item><title>{_e(title)}</title><link>{_e(link)}</link><guid isPermaLink=\"false\">{_e(guid)}</guid>"
                     f"<pubDate>{format_datetime(d)}</pubDate><description>{_e(desc)}</description></item>")
    return ('<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel>'
            "<title>Leaflet 2 plugin load test: status changes</title>"
            f"<link>{_e(base_url)}</link><description>Plugins from Leaflet's official list whose load test result against Leaflet 2 changed.</description>"
            f"<lastBuildDate>{format_datetime(now)}</lastBuildDate>" + "".join(items) + "</channel></rss>\n")


def build(data_dir: Path, out_dir: Path, base_url: str = BASE_URL, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    catalog = json.loads((data_dir / "plugins.json").read_text(encoding="utf-8"))
    probe_p = data_dir / "probe.json"
    probe = json.loads(probe_p.read_text(encoding="utf-8")) if probe_p.exists() else {}
    ev_p = data_dir / "events.json"
    events = json.loads(ev_p.read_text(encoding="utf-8")) if ev_p.exists() else []
    rs = rows(catalog, probe)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(render(rs, probe, now.strftime("%Y-%m-%d %H:%M UTC")), encoding="utf-8")
    (out_dir / "feed.xml").write_text(feed(events, base_url, now), encoding="utf-8")
    badges = out_dir / "badge"
    for row in rs:
        path = badges / (row["id"] + ".json")
        if not path.resolve().is_relative_to(badges.resolve()):
            raise ValueError(f"Invalid badge id: {row['id']}")
        path.parent.mkdir(parents=True, exist_ok=True)
        level = row["level"]
        badge = {"schemaVersion": 1, "label": "Leaflet 2", "message": level, "color": BADGE_COLORS[level]}
        path.write_text(json.dumps(badge) + "\n", encoding="utf-8")
    if probe_p.exists():
        shutil.copyfile(probe_p, out_dir / "probe.json")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    return summary(rs)
