// Load one Leaflet plugin against Leaflet 2 in jsdom and print one JSON line.
//
//   node probe.mjs <plugin-dir> <mode>
//
// <plugin-dir> is the installed package folder (…/node_modules/<name>).
// <mode> is "esm"   : Leaflet 2 as an ES module, no global L (the default in 2.0)
//         or "global": window.L = the Leaflet 2 namespace (what dist/leaflet-global.js does)
//
// The plugin is bundled with esbuild first (browser > module > main, like webpack or
// Vite), with leaflet left external. Its `require('leaflet')` or `import 'leaflet'`
// then gets the Leaflet 2 ES module namespace. A plugin that ships its own copy of Leaflet 1.x still gets
// Leaflet 2, so the result answers "does it work with Leaflet 2", not "does it install".
import { JSDOM } from 'jsdom';
import { createRequire } from 'node:module';
import Module from 'node:module';
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import * as esbuild from 'esbuild';
import { join, resolve, dirname } from 'node:path';

const [rawDir, mode = 'esm'] = process.argv.slice(2);
const pluginDir = resolve(rawDir || '.');
const out = (o) => { process.stdout.write(JSON.stringify(o) + '\n'); };

const dom = new JSDOM('<!doctype html><div id="map" style="width:400px;height:300px"></div>', {
  pretendToBeVisual: true, url: 'https://example.test/',
});
const w = dom.window;
for (const k of Object.getOwnPropertyNames(w)) {
  if (k in globalThis) continue;
  try { Object.defineProperty(globalThis, k, { value: w[k], configurable: true, writable: true }); } catch {}
}
for (const k of ['window', 'document', 'navigator', 'self', 'location']) {
  Object.defineProperty(globalThis, k, { value: k === 'window' || k === 'self' ? globalThis : w[k], configurable: true, writable: true });
}

const L = await import('leaflet');
const LMOD = Object.freeze({ ...L, __esModule: true });
const errors = [];
w.addEventListener('error', (e) => errors.push(String(e.error || e.message)));
const origConsoleError = console.error;
console.error = (...a) => errors.push(a.map(String).join(' '));

if (mode === 'global') { globalThis.L = { ...L }; }

const origLoad = Module._load;
Module._load = function (request, parent, isMain) {
  // __esModule: a default import gets undefined, as in Vite or webpack (Leaflet 2 has no default export).
  if (request === 'leaflet' || request === 'leaflet/dist/leaflet.js') return LMOD;
  if (/\.css$/.test(request)) return {};
  return origLoad.call(this, request, parent, isMain);
};

let pkg;
try { pkg = JSON.parse(readFileSync(join(pluginDir, 'package.json'), 'utf8')); }
catch (e) { out({ status: 'error', mode, error: 'no package.json: ' + String(e).slice(0, 200) }); process.exit(0); }

const before = new Set(Object.keys(globalThis.L || {}));
const appRoot = pluginDir.includes('/node_modules/') ? pluginDir.slice(0, pluginDir.lastIndexOf('/node_modules/')) : dirname(pluginDir);
const bundleFile = join(mkdtempSync(join(tmpdir(), 'l2probe-')), 'bundle.cjs');
let entry = '';
try {
  // Resolve and bundle the plugin the way an app's bundler would (browser > module > main),
  // keeping leaflet external so the plugin gets the Leaflet 2 loaded above.
  let built;
  try {
    built = await esbuild.build({
      stdin: { contents: `import ${JSON.stringify(pkg.name)};`, resolveDir: appRoot, loader: 'js' },
      bundle: true, write: false, format: 'cjs', platform: 'browser', logLevel: 'silent',
      external: ['leaflet', 'leaflet/*'], metafile: true,
      loader: Object.fromEntries(['.css', '.png', '.svg', '.gif', '.jpg', '.woff', '.woff2', '.ttf', '.eot'].map((x) => [x, 'empty'])),
    });
  } catch (e) {
    const m = (e.errors && e.errors[0]) ? e.errors[0].text : String(e);
    throw new Error('bundle: ' + m);
  }
  entry = Object.keys(built.metafile.inputs).find((k) => k.includes('node_modules/' + pkg.name + '/')) || '';
  entry = entry.slice(entry.indexOf(pkg.name + '/') + pkg.name.length + 1);
  writeFileSync(bundleFile, built.outputFiles[0].text);
  createRequire(bundleFile)(bundleFile);
  await new Promise((r) => setTimeout(r, 50));
  const added = globalThis.L ? Object.keys(globalThis.L).filter((k) => !before.has(k)) : [];
  console.error = origConsoleError;
  out({ status: 'ok', mode, entry, added: added.slice(0, 20), errors: errors.slice(0, 3).map((s) => s.slice(0, 300)) });
} catch (e) {
  console.error = origConsoleError;
  out({ status: 'fail', mode, error: (String(e && e.stack ? e.stack.split('\n')[0] : e)).slice(0, 300) });
}
process.exit(0);
