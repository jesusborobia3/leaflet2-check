# leaflet2-check

Finds Leaflet 1.x code that breaks, or quietly behaves differently, on Leaflet 2.0. Every finding points to the section of Leaflet's own [MIGRATION.md](https://github.com/Leaflet/Leaflet/blob/main/MIGRATION.md) that explains the change.

Most of the 2.0 changes are loud: the removed API throws or logs an error once you run the app. Some aren't. The guide marks those as **Silent** (a `setView(c, z, true)` that no longer resets the view, `body.leaflet-dragging` CSS that never matches again, `rotationAngle` doing nothing). This tool lists both kinds before you start, including the ones in code paths you rarely run.

No dependencies. Node 18 or later.

```sh
npx github:jesusborobia3/leaflet2-check            # scan the current directory
npx github:jesusborobia3/leaflet2-check src --no-silent
npx github:jesusborobia3/leaflet2-check . --format json > leaflet2.json
```

```
src/map.js
  13:13  error    Factory L.map() was removed.
           -> new LeafletMap(...)
           https://github.com/Leaflet/Leaflet/blob/main/MIGRATION.md#2-replace-factory-functions-with-new
  20:6   error    Leaflet 2 renamed the 'mouseover' event; listening to it logs an error and the listener never runs.
           -> 'pointerover' (note: pointer events also fire for touch and pen)
  40:4   silent   setView(center, zoom, true) no longer forces a view reset (silent).
           -> setView(center, zoom, {reset: true})
```

## GitHub Action

```yaml
- uses: actions/checkout@v4
- uses: jesusborobia3/leaflet2-check@v0
  with:
    path: .          # default
    fail-on: none    # error | warning | silent | none (default: none, annotations only)
    silent: true     # also report changes that give no error
```

Each finding shows up as an annotation on the line, so a PR that bumps `leaflet` to 2.x shows what is left to change.

For a SARIF 2.1.0 report, run from the repository root so file paths match the checkout:

```sh
npx github:jesusborobia3/leaflet2-check . --format sarif --fail-on none > leaflet2.sarif
```

Upload `leaflet2.sarif` with `github/codeql-action/upload-sarif`. Silent changes appear as notes. `--fail-on none` lets the upload step run even when the report contains errors.

## Plugins in your package.json

The tool ships with the latest results of the plugin load test below (`index/data/probe.json`). If a dependency in your `package.json` is a plugin from the official list that does not load on Leaflet 2, you get a finding on that line:

```
package.json
  7:5  warning  leaflet-gpx@2.2.0 does not load on Leaflet 2.0.0-beta.6 (TypeError: L.Icon.Default is not a constructor).
                Its prerelease leaflet-gpx@3.0.0-beta.3 loads. This is a load test, not a functional one.
           -> "leaflet-gpx": "3.0.0-beta.3"
```

It is an `error` when neither the latest release nor a newer prerelease loads, and a `warning` when only a prerelease loads, when the plugin only works with a global `window.L`, or when it loads but logs errors. Use `--index <file>` to point at another results file, or `--no-index` to skip this check.

## What it checks

| Severity | Meaning |
|---|---|
| `error` | Leaflet 2 throws or logs an error here |
| `warning` | Still works through a deprecated alias (`touchZoom`, `bubblingMouseEvents`), or a peer range that blocks the betas |
| `silent` | No error, but the behaviour changed: check it by hand |

Covered so far, by MIGRATION.md section: default and deep imports, classic `<script>` tags, `L.noConflict` (1); every lowercase factory, including `L.control.layers` and `L.tileLayer.wms` (2); nested class names like `L.Control.Zoom` and `L.CRS.Simple` (3); `mouse*` and `keypress` event names, renamed pointer methods (4); the default-icon workaround and `rotationAngle` (5); `prototype.options` (6); `extend()` and `initialize()` (7); removed `Util`, `DomUtil`, `DomEvent`, `Browser` helpers and globals (8); `preferCanvas`, radius as second argument of a circle, `setView(..., true)`, `body.leaflet-dragging`, the layers-control `<section>`, `detectRetina`, `tooltipAnchor`, `instanceof Layer` (9); TypeScript type renames and `@types/leaflet` (10); `peerDependencies` for plugins (11); removed internals (13). In `package.json` it also flags `leaflet-defaulticon-compatibility` and `leaflet-rotatedmarker`, which the guide names.

It is a pattern scanner, not a type checker:

- Comments and ordinary string literals are ignored (import paths and event names are read inside strings on purpose).
- Files that never mention Leaflet are skipped, so `$(el).on('mouseover')` in an unrelated file is not reported.
- Code written to run on both versions, as in MIGRATION.md section 11, is not reported: a `??` fallback on the same line (`L.ZoomControl ?? L.Control.Zoom`) or a Leaflet version check in the five lines above.
- `node_modules`, `dist`, `build`, `vendor` and `*.min.js` are skipped. Pass a file directly to scan a bundled plugin.
- To silence one intentional line, put `// leaflet2-check-ignore-next-line` (or `/* */`, `<!-- -->`) on the line above it; add rule ids (`// leaflet2-check-ignore-next-line factory-function`) to skip only those rules.

Rules are taken from MIGRATION.md at commit `d2ca577` (Leaflet 2.0.0-beta.6). A rule that is wrong or missing is a bug: please open an issue with the line of code.

## Plugin index

**Results: <https://jesusborobia3.github.io/leaflet2-check/>** (a filterable table of every plugin, what the author declares next to what the test shows, and the first error), with an [RSS feed](https://jesusborobia3.github.io/leaflet2-check/feed.xml) of plugins whose result changes.

To show a plugin’s load result in your README, replace `area-selection/bopenleafletareaselection` in both places with the plugin ID after `#` in its table link. The badge shows the current release, even if a prerelease fixes it.

```md
[![Leaflet 2 load test](https://img.shields.io/endpoint?url=https://jesusborobia3.github.io/leaflet2-check/badge/area-selection/bopenleafletareaselection.json)](https://jesusborobia3.github.io/leaflet2-check/#area-selection/bopenleafletareaselection)
```


`index/` tests the plugins from the [official Leaflet plugin list](https://leafletjs.com/plugins.html) against Leaflet 2. The list has a `compatible-v2` field, but the authors fill it in themselves and nobody checks it. For each plugin on npm, the index:

1. installs the latest version, and also the newest prerelease (`beta`, `next`, `alpha`...) when it is newer than `latest` (`--ignore-scripts`, with an empty environment),
2. bundles it with esbuild the way an app would (`browser` > `module` > `main`, with `leaflet` external),
3. loads it in jsdom next to Leaflet 2, first as an ES module with no global `L` and then with `window.L` (what `dist/leaflet-global.js` gives you).

Each plugin gets one level: `loads`, `loads-with-errors`, `global-only`, `fails` (with the first error), `install-failed` or `not-on-npm`. "Loads" means the file runs without throwing. It does not mean every feature works.

A [weekly workflow](.github/workflows/weekly.yml) re-reads the plugin list, picks the newest Leaflet 2.x on npm and retests every plugin whose version changed, then commits `index/data/`. To run it locally:

```sh
cd index/probe && npm install && cd ..
python3 -m l2i probe data/plugins.json data/probe.json --limit 20 --max-minutes 30
python3 -m l2i site data ../site    # the web page, into site/
```

The week's level changes go to `index/data/events.json` and from there to the RSS. The first full pass is not news, so it adds nothing to the feed.

## Tested against

- `leaflet.markercluster@2.0.0-beta.1` and `leaflet.heat@1.0.0`, which support 1.x and 2.0: 0 errors (one silent note on `instanceof L.Layer`).
- `leaflet-draw@1.0.4` (`dist/leaflet.draw-src.js`): 148 errors, mostly `extend`, `initialize`, `DomUtil` helpers and mouse events.

## Not affiliated

This is not an official Leaflet project. The migration guide is the reference; this only helps you find the places it talks about.

MIT licence.
