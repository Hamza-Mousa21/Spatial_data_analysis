// Build data/avoid-roads.json from an OpenStreetMap XML file.
// Traffic lights become road-network nodes, and Streets narrower than 4 metres
// become road-network edges. The truck routes try not to use them.
//
// Usage: node tools/avoid-nodes.mjs /path/to/nablus.osm
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const source = process.argv[2];
if (!source) throw new Error('Pass the path of an OpenStreetMap .osm file.');
const xml = readFileSync(source, 'utf8');
const graph = JSON.parse(readFileSync(new URL('../data/drive-graph.json', import.meta.url), 'utf8'));

const NARROW_WIDTH = 4;
const NODE_MATCH_METRES = 25;
const EDGE_MATCH_METRES = 12;
const NARROW_SHARE = 0.5;

const tagValue = (block, key) => block.match(new RegExp('<tag k="' + key + '" v="([^"]*)"'))?.[1];
const metres = (lat) => 111320 * Math.cos(lat * Math.PI / 180);

const nodeAt = [];
for (const [id, [lon, lat]] of Object.entries(graph.nodes)) {
  nodeAt.push({ id, x: lon * metres(lat), y: lat * 111320, lon, lat });
}

const DRIVABLE = new Set(['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'unclassified', 'residential',
  'service', 'living_street', 'track', 'motorway_link', 'trunk_link', 'primary_link', 'secondary_link', 'tertiary_link']);

const signalPoints = [];
const osmNodes = new Map();
for (const block of xml.split('<node ').slice(1)) {
  const id = block.match(/^id="(-?\d+)"/)?.[1];
  const lat = Number(block.match(/lat="([-\d.]+)"/)?.[1]);
  const lon = Number(block.match(/lon="([-\d.]+)"/)?.[1]);
  if (!id || !Number.isFinite(lat) || !Number.isFinite(lon)) continue;
  osmNodes.set(id, [lon, lat]);
  if (tagValue(block, 'highway') === 'traffic_signals') signalPoints.push([lon, lat]);
}

// Street segments of the OSM ways, with the width of their way.
const ways = [];
for (const block of xml.split('<way ').slice(1)) {
  const highway = tagValue(block, 'highway');
  if (!highway || !DRIVABLE.has(highway)) continue;
  const width = Number(tagValue(block, 'width'));
  const narrow = (Number.isFinite(width) && width > 0 && width < NARROW_WIDTH) || tagValue(block, 'narrow') === 'yes';
  const coords = [...block.matchAll(/<nd ref="(-?\d+)"\/>/g)].map((ref) => osmNodes.get(ref[1])).filter(Boolean);
  if (coords.length < 2) continue;
  ways.push({ id: block.match(/^id="(-?\d+)"/)?.[1], narrow, coords });
}

// Grid index of the street segments. Each edge takes the way that matches it.
const cell = 0.0003;
const segments = new Map();
const key = (col, row) => col + ':' + row;
for (const way of ways) {
  for (let index = 1; index < way.coords.length; index += 1) {
    const a = way.coords[index - 1];
    const b = way.coords[index];
    const col = Math.floor((a[0] + b[0]) / 2 / cell);
    const row = Math.floor((a[1] + b[1]) / 2 / cell);
    if (!segments.has(key(col, row))) segments.set(key(col, row), []);
    segments.get(key(col, row)).push({ way, a, b });
  }
}
const nearestWay = (lon, lat) => {
  const scale = metres(lat);
  const col = Math.floor(lon / cell);
  const row = Math.floor(lat / cell);
  let best = null;
  let bestDistance = EDGE_MATCH_METRES;
  for (let dx = -1; dx <= 1; dx++) {
    for (let dy = -1; dy <= 1; dy++) {
      for (const { way, a, b } of segments.get(key(col + dx, row + dy)) ?? []) {
        const ax = (a[0] - lon) * scale;
        const ay = (a[1] - lat) * 111320;
        const bx = (b[0] - lon) * scale;
        const by = (b[1] - lat) * 111320;
        const length = Math.hypot(bx - ax, by - ay) || 1;
        const t = Math.max(0, Math.min(1, -(ax * (bx - ax) + ay * (by - ay)) / (length * length)));
        const d = Math.hypot(ax + (bx - ax) * t, ay + (by - ay) * t);
        if (d < bestDistance) { bestDistance = d; best = way; }
      }
    }
  }
  return best;
};

const narrowEdges = [];
let checked = 0;
for (const [from, list] of Object.entries(graph.edges)) {
  for (const [to, , shape] of list) {
    checked += 1;
    if (!Array.isArray(shape) || shape.length < 2) continue;
    const votes = new Map();
    let matched = 0;
    for (const [lon, lat] of shape) {
      const way = nearestWay(lon, lat);
      if (!way) continue;
      matched += 1;
      votes.set(way, (votes.get(way) ?? 0) + 1);
    }
    if (!matched || matched / shape.length < 0.6) continue;
    const [way, count] = [...votes].sort((a, b) => b[1] - a[1])[0];
    if (way.narrow && count / shape.length >= NARROW_SHARE) narrowEdges.push(from + '>' + to);
  }
}

const signals = [];
let far = 0;
for (const [lon, lat] of signalPoints) {
  let best = null;
  let bestDistance = Infinity;
  for (const node of nodeAt) {
    const value = Math.hypot(node.x - lon * metres(lat), node.y - lat * 111320);
    if (value < bestDistance) { bestDistance = value; best = node.id; }
  }
  if (bestDistance > NODE_MATCH_METRES) far += 1;
  else signals.push(best);
}

const result = {
  source: 'OpenStreetMap via api.openstreetmap.org',
  generated: new Date().toISOString().slice(0, 10),
  note: 'Road-network edges along streets narrower than ' + NARROW_WIDTH + ' m, and nodes at traffic lights. Truck routes try to avoid them.',
  trafficLights: [...new Set(signals)],
  narrowEdges,
};
writeFileSync(fileURLToPath(new URL('../data/avoid-roads.json', import.meta.url)), JSON.stringify(result) + '\n');
console.log('traffic lights on the network:', result.trafficLights.length, 'of', signalPoints.length, '(too far:', far + ')');
console.log('narrow edges:', narrowEdges.length, 'of', checked);
