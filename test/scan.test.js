'use strict';
const test = require('node:test');
const assert = require('node:assert');
const path = require('path');
const { scanText, scanPath, stripComments } = require('../src/scan');
const { admitsV2, admitsV2Prerelease, checkPackageJson } = require('../src/deps');
const { rules, factoryReplacement } = require('../src/rules');
const { main, parseArgs } = require('../bin/leaflet2-check');
const { format } = require('../src/report');

const FIX = path.join(__dirname, 'fixtures', 'app');
const ids = (text, file = 'a.js') => scanText(text, file).map((f) => f.rule);

test('every rule has an id, a known severity and a MIGRATION.md section', () => {
  const seen = new Set();
  for (const r of rules) {
    assert.ok(r.id && !seen.has(r.id), r.id);
    seen.add(r.id);
    assert.ok(['error', 'warning', 'silent'].includes(r.severity), r.id);
    assert.match(r.section, /^\d+-/, r.id);
    assert.ok(r.re.global, `${r.id} regex must be global`);
  }
});

test('factory replacements follow MIGRATION.md', () => {
  assert.strictEqual(factoryReplacement('map'), 'LeafletMap');
  assert.strictEqual(factoryReplacement('geoJSON'), 'GeoJSON');
  assert.strictEqual(factoryReplacement('svgOverlay'), 'SVGOverlay');
  assert.strictEqual(factoryReplacement('latLngBounds'), 'LatLngBounds');
  assert.strictEqual(factoryReplacement('control', 'zoom'), 'ZoomControl');
  assert.strictEqual(factoryReplacement('tileLayer', 'wms'), 'WMSTileLayer');
});

test('factories are found, utilities and L.version are not double-reported', () => {
  assert.deepStrictEqual(ids("L.marker([1,2]).addTo(map);"), ['factory-function']);
  assert.deepStrictEqual(ids('L.extend({}, b);'), ['l-util-shortcut']);
  assert.deepStrictEqual(ids("if (L.version.startsWith('1.')) {}"), []);
  assert.deepStrictEqual(ids('L.Util.extend({}, b);'), ['util-removed']);
});

test('comments and plain strings do not produce findings', () => {
  assert.deepStrictEqual(ids('// L.marker([1,2])\n/* L.map("x") */\nconst s = "L.circle(";'), []);
  const s = stripComments('a // b\nc /* d */ e', false);
  assert.strictEqual(s.split('\n').length, 2);
  assert.ok(!s.includes('b') && !s.includes('d'));
});

test('URLs with // inside strings are not treated as comments', () => {
  assert.deepStrictEqual(ids("L.tileLayer('https://tile.osm.org/{z}/{x}/{y}.png');"), ['factory-function']);
});

test('import rules look inside strings', () => {
  assert.deepStrictEqual(ids("import L from 'leaflet';"), ['default-import']);
  assert.deepStrictEqual(ids("import * as L from 'leaflet';"), []);
  assert.deepStrictEqual(ids("import 'leaflet/dist/leaflet.css';"), []);
  assert.deepStrictEqual(ids("import x from 'leaflet/dist/images/marker-icon.png';"), ['default-import', 'default-icon-images'].filter((r) => r !== 'default-import'));
  assert.deepStrictEqual(ids("import {map, marker as mk, version, Marker} from 'leaflet';"), ['named-factory-import', 'named-factory-import']);
});

test('mouse events: string and object forms, DOM listeners ignored', () => {
  const f = scanText("// leaflet\nlayer.on('mouseover mouseout click', fn);", 'a.js');
  assert.deepStrictEqual(f.map((x) => x.fix.split(' ')[0]), ["'pointerover'", "'pointerout'"]);
  assert.deepStrictEqual(ids('layer.on({\n  mouseover: a,\n  click: b\n}); // leaflet'), ['mouse-event-map']);
  assert.deepStrictEqual(ids("L.DomEvent.on(el, 'mousedown', fn);"), []);
  assert.deepStrictEqual(ids("map.on('pointerover', fn); // leaflet"), []);
});

test('nested class names map to flat names', () => {
  const f = scanText('new L.Control.Zoom(); L.CRS.Simple; L.Map.TouchZoom; L.Icon.Default; L.Projection.LonLat;', 'a.js');
  assert.deepStrictEqual(f.map((x) => x.fix), ['ZoomControl', 'SimpleCRS', 'PinchZoomHandler', 'DefaultIcon', 'LonLatProjection']);
});

test('class extend and initialize', () => {
  assert.deepStrictEqual(ids('const X = L.Control.extend({\n  initialize: function (o) {}\n});'), ['class-extend', 'initialize-method']);
  assert.deepStrictEqual(ids('const X = L.Layer.extend({\n  initialize(o) { }\n});'), ['class-extend', 'initialize-method']);
  assert.deepStrictEqual(ids('class X extends L.Layer {\n  constructor(o) { super(); }\n}'), []);
});

test('dual-support code (MIGRATION.md section 11) is not reported', () => {
  assert.deepStrictEqual(ids('const Z = L.ZoomControl ?? L.Control.Zoom;'), []);
  assert.deepStrictEqual(ids("if (L.version.startsWith('1.')) {\n  MyLayer.prototype.options = Object.create(L.Layer.prototype.options);\n}"), []);
  assert.deepStrictEqual(ids('L.Layer.prototype.options.pane = "x";'), ['prototype-options']);
});

test('ignore-next-line comment skips findings on the next line only', () => {
  assert.deepStrictEqual(ids('// leaflet2-check-ignore-next-line\nL.marker([1,2]);\nL.marker([3,4]);'), ['factory-function']);
  assert.deepStrictEqual(scanText('/* leaflet2-check-ignore-next-line */\nL.marker([1,2]);\nL.marker([3,4]);', 'a.ts').map((f) => f.line), [3]);
  assert.deepStrictEqual(ids('L.marker([1,2]); // leaflet2-check-ignore-next-line\nL.marker([3,4]);'), ['factory-function']);
  assert.deepStrictEqual(ids('// leaflet2-check-ignore-next-line\n\nL.marker([1,2]);'), ['factory-function']);
  // Only a comment that opens with the directive counts; prose that mentions it hides nothing.
  assert.deepStrictEqual(ids('// TODO: drop the leaflet2-check-ignore-next-line\nL.marker([1,2]);'), ['factory-function']);
  assert.deepStrictEqual(ids('/**\n * leaflet2-check-ignore-next-line\n */\nL.marker([1,2]);'), []);
});

test('ignore-next-line with rule ids skips only those rules', () => {
  const src = "L.Util.extend({}, L.marker([1,2]));";
  assert.deepStrictEqual(ids(src), ['util-removed', 'factory-function']);
  assert.deepStrictEqual(ids(`// leaflet2-check-ignore-next-line factory-function\n${src}`), ['util-removed']);
  assert.deepStrictEqual(ids(`/* leaflet2-check-ignore-next-line util-removed, factory-function */\n${src}`), []);
  assert.deepStrictEqual(ids(`// leaflet2-check-ignore-next-line mouse-event-name -- on purpose\n${src}`), ['util-removed', 'factory-function']);
});

test('ignore-next-line works in HTML comments and not inside strings', () => {
  const tag = '<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>';
  assert.strictEqual(ids(`<!-- leaflet2-check-ignore-next-line -->\n${tag}\n${tag}`, 'index.html').length, 1);
  assert.deepStrictEqual(ids(`<!-- leaflet2-check-ignore-next-line factory-function -->\n${tag}`, 'index.html'), ['classic-script-tag']);
  assert.deepStrictEqual(ids(`<!-- leaflet2-check-ignore-next-line classic-script-tag -->\n${tag}`, 'index.html'), []);
  assert.deepStrictEqual(ids("const s = '// leaflet2-check-ignore-next-line';\nL.marker([1,2]);"), ['factory-function']);
  assert.deepStrictEqual(ids('// leaflet2-check-ignore-next-line-later\nL.marker([1,2]);'), ['factory-function']);
});

test('circle radius as second argument', () => {
  assert.ok(ids('L.circle([1, 2], 200);').includes('circle-radius-argument'));
  assert.ok(ids('new L.Circle(latlng, 50).addTo(map);').includes('circle-radius-argument'));
  assert.deepStrictEqual(ids('new L.Circle(latlng, {radius: 50});'), []);
});

test('files that never mention Leaflet are skipped for code rules', () => {
  assert.deepStrictEqual(ids("$(el).on('mouseover', f); const o = {keyCodes: 1};", 'x.js'), []);
});

test('html: classic script tag is an error, module script and comments are not', () => {
  const html = '<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>\n<script type="module" src="x/leaflet.js"></script>\n<!-- <script src="leaflet.js"></script> -->\n<script src="leaflet-global.js"></script>';
  assert.deepStrictEqual(ids(html, 'index.html'), ['classic-script-tag']);
});

test('css rules', () => {
  assert.deepStrictEqual(ids('body.leaflet-dragging .x {}\n.leaflet-safari .y {}\n.leaflet-control-layers section {}', 's.css'), ['body-leaflet-dragging', 'leaflet-safari-class', 'layers-control-section']);
});

test('typescript renames', () => {
  const f = scanText("import type {LeafletMouseEvent} from 'leaflet';\nconst o: L.Control.LayersOptions = {};", 'a.ts');
  assert.deepStrictEqual(f.map((x) => x.fix), ['LeafletPointerEvent', 'LayersControlOptions']);
});

test('peer range helpers', () => {
  assert.strictEqual(admitsV2('^1.9.4'), false);
  assert.strictEqual(admitsV2('>=1.0.0 <2'), false);
  assert.strictEqual(admitsV2('>=1.7 <3'), true);
  assert.strictEqual(admitsV2('^1.9.0 || ^2.0.0-beta.1'), true);
  assert.strictEqual(admitsV2Prerelease('^2.0.0'), false);
  assert.strictEqual(admitsV2Prerelease('^1.9.0 || ^2.0.0-beta.1'), true);
});

test('package.json: known packages and peer range', () => {
  const f = checkPackageJson(path.join(FIX, 'package.json'), 'package.json');
  assert.deepStrictEqual(f.map((x) => [x.line, x.severity]), [[6, 'error'], [7, 'silent'], [10, 'warning']]);
  const fs = require('fs');
  const os = require('os');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'l2c-'));
  fs.writeFileSync(path.join(dir, 'package.json'), JSON.stringify({ peerDependencies: { leaflet: '^2.0.0' } }, null, 2));
  const g = checkPackageJson(path.join(dir, 'package.json'), 'package.json');
  assert.strictEqual(g.length, 1);
  assert.match(g[0].message, /betas/);
});

test('fixture app: expected findings and a clean Leaflet 2 file', () => {
  const { scanned, findings } = scanPath(FIX);
  assert.strictEqual(scanned, 4);
  assert.ok(!findings.some((f) => f.file === 'src/clean.js'), 'clean.js must have no findings');
  assert.ok(!findings.some((f) => f.file === 'src/unrelated.js'));
  assert.ok(!findings.some((f) => f.file === 'src/map.js' && f.line === 18), 'string literal on line 18');
  const counts = { error: 0, warning: 0, silent: 0 };
  for (const f of findings) counts[f.severity]++;
  assert.deepStrictEqual(counts, { error: 29, warning: 1, silent: 4 });
});

test('github format escapes and annotates', () => {
  const out = format([{ file: 'a,b.js', line: 3, column: 2, rule: 'x', severity: 'silent', message: 'm\nn', fix: 'f', url: 'u' }], { format: 'github', scanned: 1 });
  assert.match(out, /^::notice file=a%2Cb\.js,line=3,col=2,title=Leaflet 2%3A x \(silent change\)::m%0An Use: f\. u/);
});

test('cli: exit codes and argument errors', () => {
  const write = process.stdout.write;
  process.stdout.write = () => true;
  try {
    assert.strictEqual(main([FIX]), 1);
    assert.strictEqual(main([FIX, '--fail-on', 'none']), 0);
    assert.strictEqual(main([path.join(FIX, 'src', 'clean.js')]), 0);
  } finally {
    process.stdout.write = write;
  }
  assert.throws(() => parseArgs(['--format', 'xml']));
  assert.deepStrictEqual(parseArgs(['src', '--no-silent']).silent, false);
});
