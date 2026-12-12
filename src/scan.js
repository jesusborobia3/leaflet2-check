'use strict';
const fs = require('fs');
const path = require('path');
const { rules, MIGRATION_URL } = require('./rules');

const CODE_EXT = new Set(['.js', '.mjs', '.cjs', '.jsx', '.ts', '.mts', '.cts', '.tsx', '.vue', '.svelte', '.astro', '.html', '.htm']);
const CSS_EXT = new Set(['.css', '.scss', '.sass', '.less']);
const HTML_EXT = new Set(['.html', '.htm', '.vue', '.svelte', '.astro', '.php', '.erb', '.njk', '.hbs']);
const DEFAULT_IGNORE = new Set(['node_modules', '.git', 'dist', 'build', 'coverage', 'vendor', '.next', '.nuxt', '.svelte-kit', 'out']);
const MAX_BYTES = 1024 * 1024;

// Files that never mention Leaflet are skipped for code rules (cuts false positives).
const MENTIONS_LEAFLET = { test: (t) => /leaflet/i.test(t) || /\bL\.[A-Za-z]/.test(t) };

function lineStarts(text) {
  const starts = [0];
  for (let i = 0; i < text.length; i++) if (text.charCodeAt(i) === 10) starts.push(i + 1);
  return starts;
}

function lineOf(starts, index) {
  let lo = 0, hi = starts.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (starts[mid] <= index) lo = mid; else hi = mid - 1;
  }
  return lo;
}

// Blank out comments, keeping offsets and newlines, so commented-out code is not reported.
// When `comments` is an array, the [start, end) offsets of each comment are pushed to it.
function stripComments(text, isCss, blankStrings = false, comments = null) {
  const out = text.split('');
  const n = text.length;
  let i = 0;
  let quote = null;
  while (i < n) {
    const c = text[i];
    const d = text[i + 1];
    if (quote) {
      if (c === '\\') {
        if (blankStrings) { out[i] = ' '; if (i + 1 < n && out[i + 1] !== '\n') out[i + 1] = ' '; }
        i += 2; continue;
      }
      if (c === quote || (c === '\n' && quote !== '`')) { quote = null; i++; continue; }
      if (blankStrings && c !== '\n') out[i] = ' ';
      i++; continue;
    }
    if (!isCss && (c === '"' || c === "'" || c === '`')) { quote = c; i++; continue; }
    if (c === '/' && d === '*') {
      const end = text.indexOf('*/', i + 2);
      const stop = end === -1 ? n : end + 2;
      for (let k = i; k < stop; k++) if (out[k] !== '\n') out[k] = ' ';
      if (comments) comments.push([i, stop]);
      i = stop; continue;
    }
    if (!isCss && c === '/' && d === '/' && (i === 0 || text[i - 1] !== ':')) {
      let k = i;
      while (k < n && text[k] !== '\n') out[k++] = ' ';
      if (comments) comments.push([i, k]);
      i = k; continue;
    }
    if (c === '<' && text.startsWith('<!--', i)) {
      const end = text.indexOf('-->', i + 4);
      const stop = end === -1 ? n : end + 3;
      for (let k = i; k < stop; k++) if (out[k] !== '\n') out[k] = ' ';
      if (comments) comments.push([i, stop]);
      i = stop; continue;
    }
    i++;
  }
  return out.join('');
}

// Code written to support 1.x and 2.0 at once (MIGRATION.md section 11): a `??` fallback on the
// same line, or a Leaflet version check in the 5 lines above, means the 1.x API is used on purpose.
const VERSION_GUARD = /\bL\.version\b|\bisV1\b|\bisLeaflet1\b|version\.startsWith\(/;
function isGuarded(lines, line) {
  if ((lines[line] || '').includes('??')) return true;
  for (let k = Math.max(0, line - 5); k <= line; k++) if (VERSION_GUARD.test(lines[k] || '')) return true;
  return false;
}

// `leaflet2-check-ignore-next-line [rule-id ...]` in a comment silences findings on the line after
// the comment: all of them, or only the listed rule ids. Returns a Map of 0-based line -> Set of
// rule ids, or null for every rule. The directive must open the comment (or a line of a block
// comment, after any leading `*`), so prose that merely mentions it does not hide anything.
const IGNORE_NEXT_LINE = /(?:^|\n)[ \t*]*leaflet2-check-ignore-next-line(?![\w-])([^\n]*)/;
function ignoredLines(text, comments, starts) {
  const ignored = new Map();
  for (const [start, end] of comments) {
    const body = text.slice(start, end).replace(/^(\/\/|\/\*|<!--)/, '').replace(/(\*\/|-->)$/, '');
    const m = IGNORE_NEXT_LINE.exec(body);
    if (!m) continue;
    const line = lineOf(starts, end - 1) + 1;
    const ids = m[1].split(' --')[0].split(/[\s,]+/).filter(Boolean);
    if (!ids.length) { ignored.set(line, null); continue; }
    if (ignored.has(line) && ignored.get(line) === null) continue;
    const set = ignored.get(line) || new Set();
    for (const id of ids) set.add(id);
    ignored.set(line, set);
  }
  return ignored;
}

function scopesFor(file) {
  const ext = path.extname(file).toLowerCase();
  const scopes = new Set();
  if (CODE_EXT.has(ext)) scopes.add('code');
  if (CSS_EXT.has(ext) || HTML_EXT.has(ext)) scopes.add('css');
  if (HTML_EXT.has(ext)) scopes.add('html');
  return scopes;
}

function scanText(text, file) {
  const scopes = scopesFor(file);
  if (!scopes.size) return [];
  const isCss = CSS_EXT.has(path.extname(file).toLowerCase());
  const comments = [];
  const clean = stripComments(text, isCss, false, comments);
  const bare = isCss ? clean : stripComments(text, false, true);
  const starts = lineStarts(text);
  const ignored = ignoredLines(text, comments, starts);
  const lines = text.split('\n');
  const codeOk = MENTIONS_LEAFLET.test(text);
  const findings = [];
  for (const rule of rules) {
    if (!scopes.has(rule.scope)) continue;
    if (rule.scope === 'code' && !codeOk) continue;
    rule.re.lastIndex = 0;
    const src = rule.strings || rule.scope !== 'code' ? clean : bare;
    let m;
    while ((m = rule.re.exec(src)) !== null) {
      if (m[0].length === 0) { rule.re.lastIndex++; continue; }
      if (rule.skip && rule.skip(m)) continue;
      const items = rule.expand ? rule.expand(m) : [null];
      const offset = m.index + (m[0].length - m[0].trimStart().length);
      const line = lineOf(starts, offset);
      if (rule.scope === 'code' && isGuarded(lines, line)) continue;
      if (ignored.has(line) && (ignored.get(line) === null || ignored.get(line).has(rule.id))) continue;
      for (const item of items) {
        findings.push({
          file,
          line: line + 1,
          column: offset - starts[line] + 1,
          rule: rule.id,
          severity: rule.severity,
          message: rule.message(m, item),
          fix: rule.fix(m, item),
          section: rule.section,
          url: `${MIGRATION_URL}#${rule.section}`,
          source: (lines[line] || '').trim().slice(0, 200),
        });
      }
    }
  }
  findings.sort((a, b) => a.line - b.line || a.column - b.column);
  return findings;
}

function* walk(dir, ignore) {
  let entries;
  try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch { return; }
  for (const e of entries) {
    if (e.name.startsWith('.') && e.name !== '.') { if (e.isDirectory()) continue; }
    const full = path.join(dir, e.name);
    if (e.isDirectory()) {
      if (ignore.has(e.name)) continue;
      yield* walk(full, ignore);
    } else if (e.isFile()) {
      yield full;
    }
  }
}

function scanPath(root, opts = {}) {
  const ignore = new Set([...DEFAULT_IGNORE, ...(opts.ignore || [])]);
  const stat = fs.statSync(root);
  const files = stat.isDirectory() ? [...walk(root, ignore)] : [root];
  const findings = [];
  let scanned = 0;
  for (const f of files) {
    if (!scopesFor(f).size) continue;
    let st;
    try { st = fs.statSync(f); } catch { continue; }
    if (st.size > MAX_BYTES) continue;
    if (/\.min\.(js|css)$/.test(f)) continue;
    const text = fs.readFileSync(f, 'utf8');
    scanned++;
    const rel = stat.isDirectory() ? path.relative(root, f) : f;
    for (const x of scanText(text, rel.split(path.sep).join('/'))) findings.push(x);
  }
  return { scanned, findings };
}

module.exports = { scanText, scanPath, stripComments };
