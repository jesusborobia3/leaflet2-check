(function (factory) { if (typeof module === 'object') { factory(require('leaflet')); } else { factory(window.L); } })(function (L) {
  L.Control.Draw = L.Control.extend({ options: {} });
});
