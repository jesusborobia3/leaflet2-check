'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const { format } = require('../src/report');
const { MIGRATION_URL } = require('../src/rules');

function cli(target, ...args) {
  const run = spawnSync(process.execPath, ['bin/leaflet2-check.js', target, '--format', 'sarif', ...args], {
    cwd: path.join(__dirname, '..'), encoding: 'utf8',
  });
  assert.equal(run.stderr, '');
  return { status: run.status, report: JSON.parse(run.stdout) };
}

test('SARIF maps fixture findings to rules and repository-relative locations', () => {
  const { status, report } = cli('test/fixtures/app');
  assert.equal(status, 1);
  assert.equal(report.version, '2.1.0');
  const [{ tool, results }] = report.runs;
  assert.equal(tool.driver.name, 'leaflet2-check');
  const ids = tool.driver.rules.map((r) => r.id);
  assert.deepEqual(ids, [...new Set(results.map((r) => r.ruleId))]);
  assert.equal(tool.driver.rules.find((r) => r.id === 'default-import').helpUri,
    MIGRATION_URL + '#1-load-leaflet-as-a-module');
  assert.deepEqual(new Set(results.map((r) => r.level)), new Set(['error', 'warning', 'note']));
  const dep = results.find((r) => r.ruleId === 'dependency');
  assert.deepEqual(dep.locations[0].physicalLocation, {
    artifactLocation: { uri: 'test/fixtures/app/package.json' },
    region: { startLine: 6, startColumn: 1 },
  });
  const source = results.find((r) => r.ruleId === 'default-import');
  assert.equal(source.locations[0].physicalLocation.artifactLocation.uri, 'test/fixtures/app/src/map.js');
  assert.match(source.message.text, /Use: /);
});

test('SARIF preserves filters and fail-on, including a clean run', () => {
  const { status, report } = cli('test/fixtures/app', '--no-silent', '--fail-on', 'none');
  assert.equal(status, 0);
  assert.ok(report.runs[0].results.every((r) => r.level !== 'note'));
  const clean = cli('test/fixtures/app/src/clean.js');
  assert.equal(clean.status, 0);
  assert.deepEqual(clean.report.runs[0].results, []);
  assert.deepEqual(clean.report.runs[0].tool.driver.rules, []);
});

test('SARIF escapes path segments and literal message braces', () => {
  const f = { rule: 'x', file: 'src/a #%.js', line: 7, column: 4, severity: 'silent',
    message: 'Use {x}', url: MIGRATION_URL + '#example' };
  const [result] = JSON.parse(format([f], { format: 'sarif' })).runs[0].results;
  assert.equal(result.message.text, 'Use {{x}}');
  assert.equal(result.locations[0].physicalLocation.artifactLocation.uri, 'src/a%20%23%25.js');
});

test('packages sharing a rule keep their own help links', () => {
  const findings = ['#a', '#b'].map((section, i) => ({
    rule: 'dependency', file: 'package.json', line: i + 1, column: 1,
    severity: 'warning', message: 'Update dependency.', url: MIGRATION_URL + section,
  }));
  const [run] = JSON.parse(format(findings, { format: 'sarif' })).runs;
  assert.deepEqual(run.tool.driver.rules, [{ id: 'dependency', helpUri: MIGRATION_URL }]);
  assert.deepEqual(run.results.map((r) => r.message.text), findings.map((f) => f.message + ' ' + f.url));
});
