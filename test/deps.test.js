'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { checkPackageJson, loadIndex, DEFAULT_INDEX } = require('../src/deps');
const { main } = require('../bin/leaflet2-check');

function tmpProject(deps, results) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'l2c-'));
  fs.writeFileSync(path.join(dir, 'package.json'), JSON.stringify({ name: 'app', dependencies: deps }, null, 2));
  const idx = path.join(dir, 'probe.json');
  fs.writeFileSync(idx, JSON.stringify({ leaflet: '2.0.0-beta.6', results }));
  return { dir, idx };
}

const RESULTS = {
  'a/ok': { id: 'a/ok', npm: 'plugin-ok', version: '1.0.0', level: 'loads' },
  'a/bad': { id: 'a/bad', npm: 'plugin-bad', version: '2.2.0', level: 'fails', detail: 'TypeError: L.Icon.Default is not a constructor',
    next: { version: '3.0.0-beta.3', level: 'loads', detail: null } },
  'a/dead': { id: 'a/dead', npm: 'plugin-dead', version: '0.6.1', level: 'fails', detail: 'TypeError: L.Control.extend is not a function',
    next: { version: '2.0.0-alpha.1', level: 'fails', detail: 'x' } },
  'a/glob': { id: 'a/glob', npm: 'plugin-glob', version: '1.0.0', level: 'global-only', detail: 'ReferenceError: L is not defined' },
  'a/none': { id: 'a/none', npm: null, version: null, level: 'not-on-npm' },
};

test('plugins from the index become findings on their package.json line', () => {
  const { dir, idx } = tmpProject({ leaflet: '^1.9.4', 'plugin-ok': '1', 'plugin-bad': '2', 'plugin-dead': '0.6', 'plugin-glob': '1', other: '1' }, RESULTS);
  const out = checkPackageJson(path.join(dir, 'package.json'), 'package.json', loadIndex(idx));
  const byName = Object.fromEntries(out.map((f) => [f.message.split('@')[0], f]));
  assert.deepStrictEqual(Object.keys(byName).sort(), ['plugin-bad', 'plugin-dead', 'plugin-glob']);
  assert.strictEqual(byName['plugin-dead'].severity, 'error');
  assert.match(byName['plugin-dead'].message, /prerelease 2\.0\.0-alpha\.1 does not load either/);
  assert.strictEqual(byName['plugin-bad'].severity, 'warning');
  assert.match(byName['plugin-bad'].message, /plugin-bad@3\.0\.0-beta\.3 loads/);
  assert.strictEqual(byName['plugin-bad'].fix, '"plugin-bad": "3.0.0-beta.3"');
  assert.strictEqual(byName['plugin-glob'].severity, 'warning');
  assert.match(byName['plugin-glob'].url, /#a%2Fglob$/);
  assert.strictEqual(byName['plugin-bad'].line, 6);
  for (const f of out) assert.match(f.message, /load test, not a functional one/);
});

test('without an index, only the packages named in MIGRATION.md are reported', () => {
  const { dir } = tmpProject({ 'plugin-bad': '2' }, RESULTS);
  assert.deepStrictEqual(checkPackageJson(path.join(dir, 'package.json'), 'package.json', null), []);
});

test('CLI: --index, --no-index and a missing index', () => {
  const { dir, idx } = tmpProject({ 'plugin-dead': '0.6' }, RESULTS);
  const write = process.stdout.write;
  const err = process.stderr.write;
  let buf = '';
  process.stdout.write = (s) => { buf += s; return true; };
  process.stderr.write = (s) => { buf += s; return true; };
  try {
    assert.strictEqual(main([dir, '--index', idx, '--format', 'json']), 1);
    assert.strictEqual(JSON.parse(buf).findings[0].rule, 'plugin');
    buf = '';
    assert.strictEqual(main([dir, '--no-index', '--format', 'json']), 0);
    assert.strictEqual(JSON.parse(buf).findings.length, 0);
    assert.strictEqual(main([dir, '--index', path.join(dir, 'nope.json')]), 2);
  } finally {
    process.stdout.write = write;
    process.stderr.write = err;
  }
});

test('the shipped index loads and has the Leaflet version it was tested with', () => {
  const idx = loadIndex(DEFAULT_INDEX);
  assert.ok(idx && /^2\./.test(idx.leaflet));
  assert.ok(Object.keys(idx.byNpm).length > 0);
});
