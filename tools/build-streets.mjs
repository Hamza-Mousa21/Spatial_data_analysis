import fs from 'node:fs';
const osmPath = process.argv[2] || 'C:/Users/hamza/AppData/Local/Temp/nablus.osm';
const osm = fs.readFileSync(osmPath, 'utf8');
const graph = JSON.parse(fs.readFileSync('data/drive-graph.json', 'utf8'));
const graphNodes = graph.nodes;

// OSM nodes
const osmNode = new Map();
const nodeRe = /<node\b[^>]*\bid="(\d+)"[^>]*\blat="([^"]+)"[^>]*\blon="([^"]+)"/g;
let m;
while ((m = nodeRe.exec(osm)) !== null) osmNode.set(m[1], [Number(m[3]), Number(m[2])]);

// nearest graph node within maxMetres
const nearestGraph = (lon, lat, maxMetres = 40) => {
  let best = null, bestD = Infinity;
  for (const [id, at] of Object.entries(graphNodes)) {
    const d = Math.hypot((at[0]-lon)*111320*Math.cos(lat*Math.PI/180), (at[1]-lat)*111320);
    if (d < bestD) { bestD = d; best = id; }
  }
  return bestD <= maxMetres ? best : null;
};

// ways
const byName = new Map();
const wayRe = /<way\b[^>]*>([\s\S]*?)<\/way>/g;
while ((m = wayRe.exec(osm)) !== null) {
  const body = m[1];
  const nameM = body.match(/<tag\s+k="name"\s+v="([^"]+)"/);
  if (!nameM) continue;
  const name = nameM[1];
  const refs = [...body.matchAll(/<nd\s+ref="(\d+)"/g)].map(x => x[1]);
  const nodes = new Set();
  for (const ref of refs) {
    if (graphNodes[ref]) { nodes.add(ref); continue; }
    const pt = osmNode.get(ref);
    if (!pt) continue;
    const id = nearestGraph(pt[0], pt[1]);
    if (id) nodes.add(id);
  }
  if (!nodes.size) continue;
  if (!byName.has(name)) byName.set(name, new Set());
  for (const id of nodes) byName.get(name).add(id);
}

const streets = [...byName.entries()]
  .map(([name, ids]) => ({ name, nodes: [...ids] }))
  .sort((a, b) => a.name.localeCompare(b.name, 'ar'));

fs.writeFileSync('data/streets.json', JSON.stringify({ streets }, null, 2));
console.log('streets:', streets.length, 'total nodes:', streets.reduce((s,x)=>s+x.nodes.length,0));
console.log('sample:', streets.slice(0,5).map(s=>s.name+':'+s.nodes.length));
