#!/usr/bin/env node
'use strict';
const fs = require('fs');
const path = require('path');
const { scanPath } = require('../src/scan');
const { checkDeps, loadIndex } = require('../src/deps');
const { format } = require('../src/report');

const HELP = `Usage: leaflet2-check [path] [options]

Finds Leaflet 1.x code that breaks, or silently changes, on Leaflet 2.0.
Every finding links to the section of Leaflet's MIGRATION.md that explains it.

Options:
  --format <text|json|github|sarif>
                               Output format (default: text; github = workflow annotations; sarif = SARIF 2.1.0)
  --fail-on <error|warning|silent|none>
                               Exit with code 1 if there is a finding at this level or above (default: error)
  --no-silent                  Hide "silent" findings (behaviour changes with no error)
  --ignore <dir>               Extra directory name to skip (repeatable)
  --index <file>               Plugin load-test results to check package.json against
                               (default: the index/data/probe.json shipped with this tool)
  --no-index                   Do not check dependencies against the plugin index
  -h, --help                   Show this help
`;

function parseArgs(argv) {
  const opts = { path: '.', format: 'text', failOn: 'error', silent: true, ignore: [], index: undefined };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '-h' || a === '--help') opts.help = true;
    else if (a === '--format') opts.format = argv[++i];
    else if (a === '--fail-on') opts.failOn = argv[++i];
    else if (a === '--no-silent') opts.silent = false;
    else if (a === '--ignore') opts.ignore.push(argv[++i]);
    else if (a === '--index') opts.index = argv[++i];
    else if (a === '--no-index') opts.index = null;
    else if (a.startsWith('--')) throw new Error(`Unknown option ${a}`);
    else opts.path = a;
  }
  if (!['text', 'json', 'github', 'sarif'].includes(opts.format)) throw new Error(`Unknown format ${opts.format}`);
  if (!['error', 'warning', 'silent', 'none'].includes(opts.failOn)) throw new Error(`Unknown --fail-on ${opts.failOn}`);
  return opts;
}

const LEVEL = { error: 3, warning: 2, silent: 1 };

function main(argv) {
  let opts;
  try { opts = parseArgs(argv); } catch (e) { process.stderr.write(`${e.message}\n\n${HELP}`); return 2; }
  if (opts.help) { process.stdout.write(HELP); return 0; }
  const root = path.resolve(opts.path);
  const { scanned, findings } = scanPath(root, { ignore: opts.ignore });
  let index;
  try { index = opts.index === null ? null : loadIndex(opts.index); } catch (e) { process.stderr.write(`Cannot read index: ${e.message}\n`); return 2; }
  if (opts.index && !index) { process.stderr.write(`Index not found: ${opts.index}\n`); return 2; }
  findings.unshift(...checkDeps(root, { index }));
  const shown = opts.silent ? findings : findings.filter((f) => f.severity !== 'silent');
  const baseDir = opts.format === 'sarif' && !fs.statSync(root).isDirectory() ? path.dirname(root) : root;
  process.stdout.write(format(shown, { format: opts.format, scanned, baseDir }));
  if (opts.failOn === 'none') return 0;
  const threshold = LEVEL[opts.failOn];
  return shown.some((f) => LEVEL[f.severity] >= threshold) ? 1 : 0;
}

if (require.main === module) process.exitCode = main(process.argv.slice(2));
module.exports = { main, parseArgs };
