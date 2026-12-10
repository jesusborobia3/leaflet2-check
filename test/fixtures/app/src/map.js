import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import iconUrl from 'leaflet/dist/images/marker-icon.png';
import { marker, Marker as M, version } from 'leaflet';
import Draw from 'leaflet/src/control/Draw.js';

delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({ iconUrl });
L.Marker.prototype.options.icon = L.icon({ iconUrl });

// L.marker([1, 2]) in a comment is ignored
/* L.polyline([]) also ignored */
const map = L.map('map', { crs: L.CRS.Simple, preferCanvas: true, touchZoom: false });
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { detectRetina: true }).addTo(map);
L.control.layers({}, {}).addTo(map);
L.tileLayer.wms('https://example.org/wms', {}).addTo(map);
const c = L.circle([51.5, -0.09], 200).addTo(map);
const url = "https://example.org/L.marker(";

layer.on('mouseover mouseout', highlight);
layer.on({ mousemove: track, click: select });
map.on('click', onClick);

const Info = L.Control.extend({
  options: { position: 'topright' },
  initialize: function (title) {
    L.setOptions(this, {});
    this._title = title;
  },
  onAdd() {
    const div = L.DomUtil.create('div', 'info');
    L.DomUtil.addClass(div, 'x');
    if (L.Browser.mobile) div.style.display = 'none';
    return div;
  },
});

const merged = L.extend({}, { a: 1 });
const p = map.mouseEventToLatLng(e);
map.setView([0, 0], 3, true);
layer.fireEvent('x');
if (obj instanceof L.Layer) {}
