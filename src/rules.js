'use strict';
// Rules derived from Leaflet's MIGRATION.md (Leaflet/Leaflet@d2ca577, v2.0.0-beta.6).
// severity:
//   error   - Leaflet 2 throws or logs an error (loud)
//   warning - still works through a deprecated alias, or needs a check
//   silent  - no error at all; behaviour changed, check by hand
// scope: 'code' (js/ts/jsx/tsx/vue/svelte/html), 'css' (css/scss/less/html), 'html'

const MIGRATION_URL = 'https://github.com/Leaflet/Leaflet/blob/main/MIGRATION.md';
const MIGRATION_COMMIT = 'd2ca577';
const LEAFLET_VERSION = '2.0.0-beta.6';

const S = {
  module: '1-load-leaflet-as-a-module',
  factories: '2-replace-factory-functions-with-new',
  flat: '3-use-the-flat-class-names',
  pointer: '4-use-pointer-events-instead-of-mouse-events',
  icon: '5-delete-your-default-marker-icon-workaround',
  merge: '6-change-defaults-with-mergeoptions',
  classes: '7-write-custom-classes-as-es-classes',
  platform: '8-use-the-platform-instead-of-removed-utilities',
  smaller: '9-smaller-changes',
  ts: '10-typescript',
  dual: '11-support-1x-and-20-from-one-release',
  internals: '13-removed-internals',
};

// Factory names whose class name is not just the capitalized factory name.
const FACTORY_EXCEPTIONS = {
  map: 'LeafletMap',
  geoJson: 'GeoJSON',
  geoJSON: 'GeoJSON',
  svg: 'SVG',
  svgOverlay: 'SVGOverlay',
  'tileLayer.wms': 'WMSTileLayer',
  'control.zoom': 'ZoomControl',
  'control.attribution': 'AttributionControl',
  'control.layers': 'LayersControl',
  'control.scale': 'ScaleControl',
};

// Lowercase L.* functions that have their own rule in section 8.
const UTIL_FUNCS = new Set(['extend', 'bind', 'stamp', 'setOptions', 'noConflict', 'version']);

function factoryReplacement(name, sub) {
  const key = sub ? `${name}.${sub}` : name;
  if (FACTORY_EXCEPTIONS[key]) return FACTORY_EXCEPTIONS[key];
  if (sub) return sub.charAt(0).toUpperCase() + sub.slice(1) + name.charAt(0).toUpperCase() + name.slice(1);
  return name.charAt(0).toUpperCase() + name.slice(1);
}

const UTIL_MAP = {
  extend: 'Object.assign(a, b)',
  bind: 'fn.bind(obj)',
  create: 'Object.create(proto)',
  isArray: 'Array.isArray(a)',
  indexOf: 'arr.indexOf(x)',
  trim: 'str.trim()',
  getParamString: "'?' + new URLSearchParams(obj)",
  requestAnimFrame: 'requestAnimationFrame(fn)',
  cancelAnimFrame: 'cancelAnimationFrame(id)',
  emptyImageUrl: "a data: URL ('data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=')",
};

const DOMUTIL_MAP = {
  addClass: 'el.classList.add(name)',
  removeClass: 'el.classList.remove(name)',
  hasClass: 'el.classList.contains(name)',
  setClass: "el.setAttribute('class', name)",
  getClass: "el.getAttribute('class')",
  remove: 'el.remove()',
  empty: 'el.replaceChildren()',
  setOpacity: 'el.style.opacity = value',
  getStyle: 'getComputedStyle(el)[prop]',
  TRANSFORM: "'transform'",
  TRANSITION: "'transition'",
  TRANSITION_END: "'transitionend'",
  disableTextSelection: 'user-select: none in CSS',
  enableTextSelection: 'remove the call (user-select in CSS)',
  preventOutline: 'nothing: focus outlines use :focus-visible',
  restoreOutline: 'nothing: focus outlines use :focus-visible',
};

const MOUSE_EVENTS = {
  mousedown: 'pointerdown', mouseup: 'pointerup', mousemove: 'pointermove',
  mouseover: 'pointerover', mouseout: 'pointerout', keypress: 'keydown',
};

const LEAFLET_CLASSES = 'Class|Evented|Layer|Control|Handler|Marker|Icon|DivIcon|Popup|Tooltip|DivOverlay|TileLayer|GridLayer|ImageOverlay|VideoOverlay|SVGOverlay|Path|Polyline|Polygon|Rectangle|Circle|CircleMarker|LayerGroup|FeatureGroup|GeoJSON|Renderer|Canvas|SVG|Map|LeafletMap|Draggable|Projection|CRS';

const rules = [
  // 1. Load Leaflet as a module
  {
    id: 'default-import', strings: true, severity: 'error', section: S.module, scope: 'code',
    re: /import\s+([A-Za-z_$][\w$]*)\s*(?:,\s*\{[^}]*\}\s*)?from\s*['"]leaflet['"]/g,
    message: () => 'Leaflet 2 has no default export.',
    fix: () => "import * as L from 'leaflet' (or named imports)",
  },
  {
    id: 'deep-import', strings: true, severity: 'error', section: S.module, scope: 'code',
    re: /['"]leaflet\/(?:src|dist)\/(?!leaflet\.css['"]|images\/)[^'"]*['"]/g,
    message: (m) => `Deep import ${m[0]} no longer resolves; only 'leaflet' and 'leaflet/dist/leaflet.css' do.`,
    fix: () => "import from 'leaflet'",
  },
  {
    id: 'require-leaflet', strings: true, severity: 'warning', section: S.module, scope: 'code',
    re: /\brequire\s*\(\s*['"]leaflet['"]\s*\)/g,
    message: () => 'Leaflet 2 is published as ES modules only.',
    fix: () => "import * as L from 'leaflet'",
  },
  {
    id: 'no-conflict', severity: 'error', section: S.module, scope: 'code',
    re: /\bL\.noConflict\s*\(/g,
    message: () => 'L.noConflict() is gone; the global build no longer supports it.',
    fix: () => "import * as L from 'leaflet' in a module",
  },
  {
    id: 'classic-script-tag', severity: 'error', section: S.module, scope: 'html',
    re: /<script\b(?![^>]*type\s*=\s*["']module["'])[^>]*\bsrc\s*=\s*["'][^"']*leaflet(?:-src)?(?:\.min)?\.js[^"']*["'][^>]*>/gi,
    message: () => 'dist/leaflet.js is an ES module now, so a classic <script> tag fails with a syntax error.',
    fix: () => 'use an import map and <script type="module">, or dist/leaflet-global.js for a global L',
  },

  // 2. Factories
  {
    id: 'factory-function', severity: 'error', section: S.factories, scope: 'code',
    re: /\bL\.([a-z][A-Za-z0-9]*)(?:\.([a-z][A-Za-z0-9]*))?\s*\(/g,
    skip: (m) => UTIL_FUNCS.has(m[1]),
    message: (m) => `Factory L.${m[1]}${m[2] ? '.' + m[2] : ''}() was removed.`,
    fix: (m) => `new ${factoryReplacement(m[1], m[2])}(...)`,
  },
  {
    id: 'named-factory-import', strings: true, severity: 'error', section: S.factories, scope: 'code',
    re: /import\s*\{([^}]*)\}\s*from\s*['"]leaflet['"]/g,
    expand: (m) => m[1].split(',').map((s) => s.trim().split(/\s+as\s+/)[0].trim())
      .filter((n) => /^[a-z]/.test(n) && n !== 'version'),
    message: (m, name) => `'${name}' is not exported by Leaflet 2 (factories are gone).`,
    fix: (m, name) => `import {${factoryReplacement(name)}} and call new ${factoryReplacement(name)}(...)`,
  },
  {
    id: 'circle-radius-argument', severity: 'error', section: S.smaller, scope: 'code',
    re: /\b(?:L\.circle|(?:new\s+)?(?:L\.)?Circle)\s*\(\s*(?:\[[^\]]*\]|[\w$.]+(?:\([^()]*\))?)\s*,\s*[\d.]+\s*[,)]/g,
    message: () => 'Circle no longer takes the radius as the second argument; this throws.',
    fix: () => 'new Circle(latlng, {radius: 200})',
  },

  // 3. Flat class names
  {
    id: 'nested-class-name', severity: 'error', section: S.flat, scope: 'code',
    re: /\b(?:L\.)?(Control\.(?:Zoom|Attribution|Layers|Scale)|TileLayer\.WMS|Icon\.Default|CRS\.(?:EPSG3857|EPSG3395|EPSG4326|EPSG900913|Simple|Earth)|Projection\.(?:LonLat|Mercator|SphericalMercator)|Map\.(?:BoxZoom|DoubleClickZoom|Drag|Keyboard|ScrollWheelZoom|TapHold|TouchZoom))\b(?!\s*:)/g,
    message: (m) => `${m[1]} is now a top-level export with its own name.`,
    fix: (m) => {
      const [a, b] = m[1].split('.');
      const table = {
        'Control': `${b}Control`, 'TileLayer': 'WMSTileLayer', 'Icon': 'DefaultIcon',
        'CRS': ['Simple', 'Earth'].includes(b) ? `${b}CRS` : b,
        'Projection': `${b}Projection`,
        'Map': b === 'TouchZoom' ? 'PinchZoomHandler' : `${b}Handler`,
      };
      return table[a];
    },
  },

  // 4. Pointer events
  {
    id: 'mouse-event-name', strings: true, severity: 'error', section: S.pointer, scope: 'code',
    re: /\.(?:on|off|once)\s*\(\s*['"`]([^'"`]*)['"`]/g,
    expand: (m) => m[1].split(/\s+/).filter((e) => MOUSE_EVENTS[e]),
    message: (m, ev) => `Leaflet 2 renamed the '${ev}' event; listening to it logs an error and the listener never runs.`,
    fix: (m, ev) => `'${MOUSE_EVENTS[ev]}' (note: pointer events also fire for touch and pen)`,
  },
  {
    id: 'mouse-event-map', strings: true, severity: 'error', section: S.pointer, scope: 'code',
    re: /\.(?:on|off|once)\s*\(\s*\{([^}]*)/g,
    expand: (m) => [...m[1].matchAll(/['"]?\b(mouse(?:down|up|move|over|out)|keypress)\b['"]?\s*:/g)].map((x) => x[1]),
    message: (m, ev) => `Leaflet 2 renamed the '${ev}' event; the listener never runs.`,
    fix: (m, ev) => `${MOUSE_EVENTS[ev]}: ... (pointer events also fire for touch and pen)`,
  },
  {
    id: 'mouse-event-methods', severity: 'error', section: S.pointer, scope: 'code',
    re: /\b(mouseEventToContainerPoint|mouseEventToLayerPoint|mouseEventToLatLng|getMousePosition)\b/g,
    message: (m) => `${m[1]} was renamed.`,
    fix: (m) => m[1].replace('mouseEvent', 'pointerEvent').replace('getMousePosition', 'getPointerPosition'),
  },
  {
    id: 'bubbling-mouse-events', severity: 'warning', section: S.pointer, scope: 'code',
    re: /\bbubblingMouseEvents\b/g,
    message: () => 'bubblingMouseEvents still works but is renamed.',
    fix: () => 'bubblingPointerEvents',
  },
  {
    id: 'touch-zoom', severity: 'warning', section: S.pointer, scope: 'code',
    re: /\btouchZoom\b/g,
    message: () => 'The touchZoom option and handler are renamed; the old name logs a warning.',
    fix: () => 'pinchZoom',
  },

  // 5. Default icon
  {
    id: 'default-icon-images', strings: true, severity: 'error', section: S.icon, scope: 'code',
    re: /['"]leaflet\/dist\/images\/[^'"]*['"]/g,
    message: () => 'The marker image files are gone; the default icon is an inline SVG.',
    fix: () => 'delete the default-icon workaround',
  },
  {
    id: 'default-icon-workaround', severity: 'error', section: S.icon, scope: 'code',
    re: /\b(_getIconUrl|Default\.imagePath)\b/g,
    message: (m) => `${m[1]} belongs to the 1.x default-icon workaround, which breaks in 2.0.`,
    fix: () => 'delete it; the default marker works with any bundler or CDN',
  },
  {
    id: 'rotation-angle', severity: 'silent', section: S.icon, scope: 'code',
    re: /\brotationAngle\b/g,
    message: () => 'rotationAngle (leaflet-rotatedmarker) silently does nothing on 2.0.',
    fix: () => 'use the built-in rotation option / setRotation()',
  },

  // 6. mergeOptions
  {
    id: 'prototype-options', severity: 'error', section: S.merge, scope: 'code',
    re: new RegExp(`\\b(?:L\\.)?(${LEAFLET_CLASSES}|[A-Z]\\w*Control)\\.prototype\\.options\\b`, 'g'),
    message: (m) => `${m[1]}.prototype.options no longer exists; setting it throws "Cannot set properties of undefined".`,
    fix: (m) => `${m[1]}.mergeOptions({...}) (read defaults from ${m[1]}.defaultOptions)`,
  },

  // 7. ES classes
  {
    id: 'class-extend', severity: 'error', section: S.classes, scope: 'code',
    re: new RegExp(`\\b(?:L\\.(?!Util\\.)[A-Z][\\w.]*|(?:${LEAFLET_CLASSES}))\\.extend\\s*\\(`, 'g'),
    message: (m) => `${m[0].replace(/\s*\($/, '')}() is gone in 2.0.`,
    fix: () => 'class X extends ... { static defaultOptions = {...}; constructor() { super(); ... } }',
  },
  {
    id: 'initialize-method', severity: 'error', section: S.classes, scope: 'code',
    re: /(?:^|[\s,{])initialize\s*(?::\s*function\b|\([^)]*\)\s*\{)/g,
    message: () => 'A class with an initialize() method throws when constructed in Leaflet 2.',
    fix: () => 'move the setup into constructor() after super()',
  },
  {
    id: 'mixin-events', severity: 'error', section: S.internals, scope: 'code',
    re: /\b(?:L\.)?Mixin\.Events\b/g,
    message: () => 'L.Mixin.Events is gone.',
    fix: () => 'extend Evented',
  },
  {
    id: 'super-property', severity: 'error', section: S.internals, scope: 'code',
    re: /\.__super__\b/g,
    message: () => 'Class.__super__ is gone.',
    fix: () => 'super or Object.getPrototypeOf()',
  },

  // 8. Removed utilities
  {
    id: 'l-util-shortcut', severity: 'error', section: S.platform, scope: 'code',
    re: /\bL\.(extend|bind|stamp|setOptions)\s*\(/g,
    message: (m) => `L.${m[1]}() was removed.`,
    fix: (m) => ({ extend: 'Object.assign(a, b)', bind: 'fn.bind(obj)', stamp: 'Util.stamp(obj)', setOptions: 'Util.setOptions(obj, options)' })[m[1]],
  },
  {
    id: 'util-removed', severity: 'error', section: S.platform, scope: 'code',
    re: /\b(?:L\.)?Util\.(extend|bind|create|isArray|indexOf|trim|getParamString|requestAnimFrame|cancelAnimFrame|emptyImageUrl)\b/g,
    message: (m) => `Util.${m[1]} was removed.`,
    fix: (m) => UTIL_MAP[m[1]],
  },
  {
    id: 'domutil-removed', severity: 'error', section: S.platform, scope: 'code',
    re: /\b(?:L\.)?DomUtil\.(addClass|removeClass|hasClass|setClass|getClass|remove|empty|setOpacity|getStyle|TRANSFORM|TRANSITION_END|TRANSITION|disableTextSelection|enableTextSelection|preventOutline|restoreOutline)\b/g,
    message: (m) => `DomUtil.${m[1]} was removed.`,
    fix: (m) => DOMUTIL_MAP[m[1]],
  },
  {
    id: 'domevent-removed', severity: 'error', section: S.platform, scope: 'code',
    re: /\b(?:L\.)?DomEvent\.(addListener|removeListener|getPropagationPath|PointerEvents|getWheelPxFactor|isExternalTarget)\b/g,
    message: (m) => `DomEvent.${m[1]} was removed.`,
    fix: (m) => ({ addListener: 'DomEvent.on', removeListener: 'DomEvent.off', getPropagationPath: 'e.composedPath()' })[m[1]] || 'drop it: pointer tracking is internal',
  },
  {
    id: 'evented-aliases', severity: 'error', section: S.platform, scope: 'code',
    re: /\.(addOneTimeEventListener|fireEvent|hasEventListeners)\s*\(/g,
    message: (m) => `Evented#${m[1]} alias was removed.`,
    fix: (m) => ({ addOneTimeEventListener: 'once', fireEvent: 'fire', hasEventListeners: 'listens' })[m[1]],
  },
  {
    id: 'browser-namespace', severity: 'error', section: S.platform, scope: 'code',
    re: /\b(?:L\.)?Browser\.([a-z][\w]*)\b/g,
    message: (m) => `The Browser namespace (Browser.${m[1]}) was removed.`,
    fix: (m) => ({ mobile: "matchMedia('(pointer: coarse)').matches", retina: 'devicePixelRatio > 1', touch: 'always true', pointer: 'always true' })[m[1]] || 'feature detection, or remove the branch',
  },
  {
    id: 'removed-globals', severity: 'error', section: S.platform, scope: 'code',
    re: /\b(L_NO_TOUCH|L_DISABLE_3D)\b/g,
    message: (m) => `The ${m[1]} global is gone.`,
    fix: () => 'remove it',
  },
  {
    id: 'leaflet-safari-class', severity: 'error', section: S.platform, scope: 'css',
    re: /\.leaflet-safari\b/g,
    message: () => 'The leaflet-safari CSS class is gone.',
    fix: () => 'remove the rule or use feature queries',
  },

  // 9. Smaller changes
  {
    id: 'prefer-canvas', severity: 'error', section: S.smaller, scope: 'code',
    re: /\bpreferCanvas\s*:/g,
    message: () => 'preferCanvas is removed and logs an error.',
    fix: () => 'renderer: new Canvas()',
  },
  {
    id: 'setview-reset-boolean', severity: 'silent', section: S.smaller, scope: 'code',
    re: /\.setView\s*\([^;]*,\s*true\s*\)/g,
    message: () => 'setView(center, zoom, true) no longer forces a view reset (silent).',
    fix: () => 'setView(center, zoom, {reset: true})',
  },
  {
    id: 'body-leaflet-dragging', severity: 'silent', section: S.smaller, scope: 'css',
    re: /\bbody\s*\.leaflet-dragging\b/g,
    message: () => 'leaflet-dragging is set on the map container now, not on <body>; this selector no longer matches (silent).',
    fix: () => 'use the dragstart/dragend events or map.dragging.moving()',
  },
  {
    id: 'layers-control-section', severity: 'silent', section: S.smaller, scope: 'css',
    re: /\.leaflet-control-layers[\w-]*\s+section\b/g,
    message: () => 'The layers control list is a <fieldset>, not a <section> (silent).',
    fix: () => 'target fieldset or a class instead',
  },
  {
    id: 'detect-retina-native-zoom', severity: 'silent', section: S.smaller, scope: 'code',
    re: /\bdetectRetina\s*:\s*true\b/g,
    message: () => 'detectRetina now applies only at devicePixelRatio >= 1.5 and requests the right native zoom (silent). Remove any +1 workaround on minNativeZoom/maxNativeZoom.',
    fix: () => 'check minNativeZoom / maxNativeZoom',
  },
  {
    id: 'tooltip-anchor', severity: 'silent', section: S.smaller, scope: 'code',
    re: /\btooltipAnchor\s*:/g,
    message: () => 'tooltipAnchor is applied differently for left/top/bottom/center tooltips (silent).',
    fix: () => 'remove alignment workarounds and re-check tooltip positions',
  },
  {
    id: 'popup-instanceof-layer', severity: 'silent', section: S.smaller, scope: 'code',
    re: /\binstanceof\s+(?:L\.)?Layer\b/g,
    message: () => 'Popups and tooltips are no longer instanceof Layer (silent).',
    fix: () => 'check for Popup/Tooltip explicitly if this branch must see them',
  },

  // 10. TypeScript
  {
    id: 'ts-nested-type', severity: 'error', section: S.ts, scope: 'code',
    re: /\b(?:L\.)?(Control|TileLayer)\.(\w+Options)\b/g,
    message: (m) => `Type ${m[1]}.${m[2]} is flat in Leaflet 2's own types.`,
    fix: (m) => (m[1] === 'Control' ? `${m[2].replace('Options', '')}ControlOptions` : `${m[2].replace('Options', '')}TileLayerOptions`),
  },
  {
    id: 'ts-removed-types', severity: 'error', section: S.ts, scope: 'code',
    re: /\b(LeafletMouseEvent|LeafletEventHandlerFnMap)\b/g,
    message: (m) => `Type ${m[1]} does not exist in Leaflet 2's types.`,
    fix: (m) => (m[1] === 'LeafletMouseEvent' ? 'LeafletPointerEvent' : "per-class event maps; on() infers the type from the event name"),
  },

  // 13. Removed internals
  {
    id: 'removed-internals', severity: 'error', section: S.internals, scope: 'code',
    re: /\b(LineUtil\._flat|Polyline\._flat|PosAnimation|_leaflet_pos|_leaflet_events|_leaflet_disable_click|_leaflet_disable_events|_leaflet_focus_handler|_refocusOnMap|keyCodes)\b/g,
    message: (m) => `${m[1]} was removed or is no longer set.`,
    fix: (m) => ({
      'LineUtil._flat': 'LineUtil.isFlat', 'Polyline._flat': 'LineUtil.isFlat', _leaflet_pos: 'DomUtil.getPosition(el)',
      keyCodes: 'KeyboardHandler.keys (KeyboardEvent.key values)', _refocusOnMap: 'drop the call',
    })[m[1]] || 'DomEvent.disableClickPropagation / DomEvent.stopPropagation',
  },
  {
    id: 'canvas-mouse-internals', severity: 'warning', section: S.internals, scope: 'code',
    re: /\b(_handleMouseHover|_handleMouseOut)\b/g,
    message: (m) => `Canvas no longer handles pointer events itself; ${m[1]} is gone.`,
    fix: () => 'override _layerAt(e, click) for custom hit-testing',
  },
];

module.exports = { rules, MIGRATION_URL, MIGRATION_COMMIT, LEAFLET_VERSION, factoryReplacement, MOUSE_EVENTS };
