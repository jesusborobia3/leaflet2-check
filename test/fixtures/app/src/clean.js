// A Leaflet 2 file: nothing to report.
import { LeafletMap, TileLayer, Marker, LayersControl, Circle, version } from 'leaflet';

const map = new LeafletMap('map').setView([51.505, -0.09], 13);
new TileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19 }).addTo(map);
new Marker([51.5, -0.09]).addTo(map);
new LayersControl({}, {}).addTo(map);
new Circle([51.5, -0.09], { radius: 200 }).addTo(map);
map.on('pointerover', () => {});
console.log(version);
