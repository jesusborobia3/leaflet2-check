'use strict';
const { LEAFLET_VERSION, MIGRATION_COMMIT } = require('./rules');

const LABEL = { error: 'error', warning: 'warning', silent: 'silent' };

function summary(findings) {
  const c = { error: 0, warning: 0, silent: 0 };
  for (const f of findings) c[f.severity]++;
  return c;
}

function escapeData(s) {
  return String(s).replace(/%/g, '%25').replace(/\r/g, '%0D').replace(/\n/g, '%0A');
}

function escapeProp(s) {
  return escapeData(s).replace(/:/g, '%3A').replace(/,/g, '%2C');
}

function format(findings, { format: fmt = 'text', scanned = 0 } = {}) {
  const c = summary(findings);
  if (fmt === 'json') {
    return JSON.stringify({ leaflet: LEAFLET_VERSION, migration: MIGRATION_COMMIT, scanned, summary: c, findings }, null, 2) + '\n';
  }
  if (fmt === 'github') {
    const lines = findings.map((f) => {
      const level = f.severity === 'error' ? 'error' : f.severity === 'warning' ? 'warning' : 'notice';
      const title = `Leaflet 2: ${f.rule}${f.severity === 'silent' ? ' (silent change)' : ''}`;
      const msg = `${f.message}${f.fix ? ` Use: ${f.fix}.` : ''} ${f.url}`;
      return `::${level} file=${escapeProp(f.file)},line=${f.line},col=${f.column},title=${escapeProp(title)}::${escapeData(msg)}`;
    });
    lines.push(`Leaflet 2 check: ${c.error} errors, ${c.warning} warnings, ${c.silent} silent changes in ${scanned} files.`);
    return lines.join('\n') + '\n';
  }
  const out = [];
  let current = null;
  for (const f of findings) {
    if (f.file !== current) { out.push(`\n${f.file}`); current = f.file; }
    out.push(`  ${f.line}:${f.column}  ${LABEL[f.severity].padEnd(7)}  ${f.message}`);
    if (f.fix) out.push(`           -> ${f.fix}`);
    out.push(`           ${f.url}`);
  }
  out.push(`\n${c.error} errors, ${c.warning} warnings, ${c.silent} silent changes in ${scanned} files (rules from MIGRATION.md @ ${MIGRATION_COMMIT}, Leaflet ${LEAFLET_VERSION}).`);
  return out.join('\n') + '\n';
}

module.exports = { format, summary };
