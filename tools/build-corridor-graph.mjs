// Build data/corridor-graph.json: the real roads between the Nablus city
// network and the two disposal places (Al-Sairafi transfer station and
// Zahrat al-Finjan landfill).
//
// The project driving graph covers the city only. This script downloads the
// OpenStreetMap ways around the city and north of it, then keeps the roads that
// reach outside the city box. The node ids are the same OpenStreetMap ids as in
// data/drive-graph.json, so the two graphs join at the city edge.
//
// Run: node tools/build-corridor-graph.mjs
import { readFileSync, writeFileSync } from 'node:fs';

const CITY = JSON.parse(readFileSync(new URL('../data/drive-graph.json', import.meta.url), 'utf8'));
const OUT = new URL('../data/corridor-graph.json', import.meta.url);
const USER_AGENT = 'nablus-bin/0.1';

// Small tiles, because the OpenStreetMap API allows 50,000 nodes per request.
const TILES = [
  [35.17, 32.24, 35.29, 32.29],
  [35.17, 32.29, 35.29, 32.34],
  [35.17, 32.34, 35.29, 32.40],
  [35.28, 32.21, 35.34, 32.27],
];

// Paved public roads only. Farm tracks are left out, because a truck route that
// runs over fields is not a road route. Tracks are kept only near the two
// disposal gates, where the last part of the trip has no other road.
const DRIVABLE = new Set([
  'motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'unclassified',
  'residential', 'living_street', 'service',
  'motorway_link', 'trunk_link', 'primary_link', 'secondary_link', 'tertiary_link',
]);
const TRACK = 'track';
const GATES = [[35.207831, 32.379858], [35.30566, 32.23814]];
const GATE_RADIUS = 1500;

const metres = (a, b) => {
  const rad = Math.PI / 180;
  const dx = (b[0] - a[0]) * rad * 6371000 * Math.cos(((a[1] + b[1]) / 2) * rad);
  const dy = (b[1] - a[1]) * rad * 6371000;
  return Math.hypot(dx, dy);
};

function cityBox() {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of Object.values(CITY.nodes)) {
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
  }
  return { x0, y0, x1, y1 };
}

async function tile(box) {
  const url = 'https://api.openstreetmap.org/api/0.6/map?bbox=' + box.join(',');
  const response = await fetch(url, { headers: { 'User-Agent': USER_AGENT }, signal: AbortSignal.timeout(300000) });
  if (!response.ok) throw new Error('OpenStreetMap returned HTTP ' + response.status + ' for ' + box.join(','));
  return response.text();
}

async function main() {
  const box = cityBox();
  const nodes = new Map(Object.entries(CITY.nodes));
  const cityNodes = new Set(nodes.keys());
  const ways = new Map();

  for (const corners of TILES) {
    const xml = await tile(corners);
    for (const [, id, lat, lon] of xml.matchAll(/<node id="(-?\d+)"[^>]*lat="([-\d.]+)"[^>]*lon="([-\d.]+)"/g)) {
      nodes.set(id, [Number(lon), Number(lat)]);
    }
    for (const [, id, body] of xml.matchAll(/<way id="(-?\d+)"[^>]*>([\s\S]*?)<\/way>/g)) {
      if (ways.has(id)) continue;
      const tags = {};
      for (const [, key, value] of body.matchAll(/<tag k="([^"]+)" v="([^"]*)"/g)) tags[key] = value;
      if (!DRIVABLE.has(tags.highway) && tags.highway !== TRACK) continue;
      const refs = [...body.matchAll(/<nd ref="(-?\d+)"\/>/g)].map(match => match[1]);
      if (refs.length < 2) continue;
      if (tags.highway === TRACK) {
        const nearGate = refs.some((ref) => {
          const at = nodes.get(ref);
          return at && GATES.some((gate) => metres(at, gate) <= GATE_RADIUS);
        });
        if (!nearGate) continue;
      }
      ways.set(id, { refs, oneway: tags.oneway, highway: tags.highway });
    }
    console.log('tile', corners.join(','), '-> nodes', nodes.size, 'ways', ways.size);
  }

  // Keep a way only when it reaches outside the city box, so the city routing
  // numbers do not change. Its inner end joins the city graph by node id.
  const outside = at => at[0] < box.x0 || at[0] > box.x1 || at[1] < box.y0 || at[1] > box.y1;
  const outNodes = {};
  const edges = {};
  let kept = 0;
  for (const { refs, oneway, highway } of ways.values()) {
    const at = refs.map(id => nodes.get(id));
    if (!at.some(point => point && outside(point))) continue;
    kept += 1;
    for (let i = 1; i < refs.length; i++) {
      const from = refs[i - 1];
      const to = refs[i];
      const a = nodes.get(from);
      const b = nodes.get(to);
      if (!a || !b) continue;
      for (const id of [from, to]) if (!cityNodes.has(id)) outNodes[id] = nodes.get(id);
      const length = metres(a, b);
      const forward = oneway !== '-1';
      const backward = !['yes', 'true', '1'].includes(oneway);
      // The fourth item is the road class. The router uses it to keep trucks on
      // main streets and off farm tracks.
      if (forward) (edges[from] ??= []).push([to, length, [a, b], highway]);
      if (backward) (edges[to] ??= []).push([from, length, [b, a], highway]);
    }
  }

  const document = {
    type: 'road-graph',
    source: 'OpenStreetMap contributors, ODbL',
    source_url: 'https://www.openstreetmap.org',
    retrieved: new Date().toISOString().slice(0, 10),
    tiles: TILES,
    ways: kept,
    nodes: outNodes,
    edges,
  };
  writeFileSync(OUT, JSON.stringify(document));
  console.log('kept', kept, 'ways:', Object.keys(outNodes).length, 'new nodes,', Object.keys(edges).length, 'edge starts');
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
