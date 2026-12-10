'use strict';
const fs = require('fs');
const path = require('path');
const { MIGRATION_URL } = require('./rules');

// Packages MIGRATION.md names explicitly. The full plugin readiness table comes from data/plugins.json (later).
const KNOWN = {
  '@types/leaflet': { severity: 'warning', section: '10-typescript', message: 'Leaflet 2 ships its own types; uninstall @types/leaflet.' },
  'leaflet-defaulticon-compatibility': { severity: 'error', section: '5-delete-your-default-marker-icon-workaround', message: 'Not needed and breaks on 2.0: the default marker is an inline SVG. Remove it.' },
  'leaflet-rotatedmarker': { severity: 'silent', section: '5-delete-your-default-marker-icon-workaround', message: 'Does not work on 2.0 and fails silently. Use the built-in rotation option.' },
};

function finding(file, severity, message, section, rule) {
  return { file, line: 1, column: 1, rule, severity, message, fix: '', section, url: `${MIGRATION_URL}#${section}`, source: '' };
}

function lineOfKey(text, key) {
  const i = text.indexOf(`"${key}"`);
  return i < 0 ? 1 : text.slice(0, i).split('\n').length;
}

// Does a semver range string admit Leaflet 2 (including prereleases)?
function partAdmitsV2(part) {
  const p = part.trim();
  if (/^(\*|latest|next|x|)$/.test(p)) return true;
  if (/(^|[\s^~=v])2(\.|$|\s|-|x)/.test(p) && !/<\s*2(\D|$)/.test(p)) return true;
  const lower = p.match(/>=?\s*v?(\d+)/);
  if (!lower || Number(lower[1]) > 2) return false;
  const upper = p.match(/<(=?)\s*v?(\d+)(?:\.(\d+))?/);
  if (!upper) return true;
  const major = Number(upper[2]);
  if (major > 2) return true;
  if (major === 2) return upper[1] === '=' || Number(upper[3] || 0) > 0;
  return false;
}

// Does a semver range string admit Leaflet 2 (including prereleases)?
function admitsV2(range) {
  if (!range) return false;
  return range.split('||').some(partAdmitsV2);
}

function admitsV2Prerelease(range) {
  return range.split('||').some((p) => /2\.\d+\.\d+-/.test(p) || /^\s*(\*|next)\s*$/.test(p));
}

function checkPackageJson(file, rel) {
  const text = fs.readFileSync(file, 'utf8');
  let pkg;
  try { pkg = JSON.parse(text); } catch { return []; }
  const out = [];
  const sections = ['dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies'];
  const all = {};
  for (const s of sections) Object.assign(all, pkg[s] || {});
  for (const [name, info] of Object.entries(KNOWN)) {
    if (all[name]) {
      const f = finding(rel, info.severity, `${name}: ${info.message}`, info.section, 'dependency');
      f.line = lineOfKey(text, name);
      out.push(f);
    }
  }
  const peer = pkg.peerDependencies && pkg.peerDependencies.leaflet;
  if (peer) {
    if (!admitsV2(peer)) {
      const f = finding(rel, 'warning', `peerDependencies.leaflet is "${peer}", which does not admit Leaflet 2. Plugins that support both should declare "^1.9.0 || ^2.0.0-beta.1".`, '11-support-1x-and-20-from-one-release', 'peer-range');
      f.line = lineOfKey(text, 'leaflet');
      out.push(f);
    } else if (!admitsV2Prerelease(peer)) {
      const f = finding(rel, 'warning', `peerDependencies.leaflet is "${peer}". A plain ^2.0.0 does not match the betas, so npm refuses to install next to one; add "|| ^2.0.0-beta.1".`, '11-support-1x-and-20-from-one-release', 'peer-range');
      f.line = lineOfKey(text, 'leaflet');
      out.push(f);
    }
  }
  out.sort((a, b) => a.line - b.line);
  return out;
}

function checkDeps(root) {
  const out = [];
  const st = fs.statSync(root);
  const dir = st.isDirectory() ? root : path.dirname(root);
  const pj = path.join(dir, 'package.json');
  if (fs.existsSync(pj)) out.push(...checkPackageJson(pj, 'package.json'));
  return out;
}

module.exports = { checkDeps, checkPackageJson, admitsV2, admitsV2Prerelease, KNOWN };
